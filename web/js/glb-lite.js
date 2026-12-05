/* A small reader for .glb files (binary glTF 2.0) for the pond birds: the meshes of an image-to-3D model with their base
   colour texture, merged into one BufferGeometry in the model's own space (node transforms applied). Enough for the
   models Meshy / Tripo / Rodin export; not a general glTF loader: no Draco / meshopt compression (export without it),
   no skins, morph targets or animations (the pond birds are rigged in pond-pelican.js), only the first texture.
   readGlb(arrayBuffer) -> Promise<{ geometry, texture | null, info }>. */
import * as THREE from './lib/three.module.min.js';

const SIZE = { SCALAR: 1, VEC2: 2, VEC3: 3, VEC4: 4, MAT4: 16 };
const TYPED = { 5120: Int8Array, 5121: Uint8Array, 5122: Int16Array, 5123: Uint16Array, 5125: Uint32Array, 5126: Float32Array };
const NORM = { 5120: 127, 5121: 255, 5122: 32767, 5123: 65535 };

export async function readGlb(buf) {
  const dv = new DataView(buf);
  if (dv.getUint32(0, true) !== 0x46546c67) throw new Error('not a .glb file');
  let json = null, bin = null;
  for (let o = 12; o < dv.byteLength;) {
    const len = dv.getUint32(o, true), type = dv.getUint32(o + 4, true);
    if (type === 0x4e4f534a) json = JSON.parse(new TextDecoder().decode(new Uint8Array(buf, o + 8, len)));
    else if (type === 0x004e4942) bin = new Uint8Array(buf, o + 8, len);
    o += 8 + len;
  }
  const used = json.extensionsRequired || [];
  if (used.length) throw new Error('export the model without ' + used.join(', ') + ' (compression is not supported)');

  const view = (i) => { const v = json.bufferViews[i]; return { bytes: bin.subarray(v.byteOffset || 0, (v.byteOffset || 0) + v.byteLength), stride: v.byteStride || 0 }; };
  const read = (i) => {
    // an accessor as a plain Float32Array (or Uint32Array for indices), strides and normalised integers resolved
    const a = json.accessors[i], n = SIZE[a.type], T = TYPED[a.componentType], es = T.BYTES_PER_ELEMENT;
    const out = new Float32Array(a.count * n);
    if (a.bufferView === undefined) return out;
    const { bytes, stride } = view(a.bufferView);
    const st = stride || n * es, base = a.byteOffset || 0;
    const d = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
    const get = { 5120: 'getInt8', 5121: 'getUint8', 5122: 'getInt16', 5123: 'getUint16', 5125: 'getUint32', 5126: 'getFloat32' }[a.componentType];
    const k = a.normalized && NORM[a.componentType] ? 1 / NORM[a.componentType] : 1;
    for (let e = 0; e < a.count; e++) for (let c = 0; c < n; c++) out[e * n + c] = d[get](base + e * st + c * es, true) * k;
    return out;
  };

  const pos = [], nor = [], uv = [], idx = [];
  let texIndex = null, prims = 0;
  const m = new THREE.Matrix4(), nm = new THREE.Matrix3(), v = new THREE.Vector3();
  const walk = (ni, parent) => {
    const node = json.nodes[ni];
    const local = new THREE.Matrix4();
    if (node.matrix) local.fromArray(node.matrix);
    else local.compose(new THREE.Vector3(...(node.translation || [0, 0, 0])), new THREE.Quaternion(...(node.rotation || [0, 0, 0, 1])), new THREE.Vector3(...(node.scale || [1, 1, 1])));
    const world = parent.clone().multiply(local);
    if (node.mesh !== undefined) for (const p of json.meshes[node.mesh].primitives) {
      if ((p.mode ?? 4) !== 4) continue;                                       // triangles only
      prims++;
      const P = read(p.attributes.POSITION), base = pos.length / 3;
      const N = p.attributes.NORMAL !== undefined ? read(p.attributes.NORMAL) : null;
      const U = p.attributes.TEXCOORD_0 !== undefined ? read(p.attributes.TEXCOORD_0) : null;
      m.copy(world); nm.getNormalMatrix(world);
      for (let e = 0; e < P.length / 3; e++) {
        v.set(P[3 * e], P[3 * e + 1], P[3 * e + 2]).applyMatrix4(m); pos.push(v.x, v.y, v.z);
        if (N) { v.set(N[3 * e], N[3 * e + 1], N[3 * e + 2]).applyMatrix3(nm).normalize(); nor.push(v.x, v.y, v.z); } else nor.push(0, 0, 0);
        uv.push(U ? U[2 * e] : 0, U ? U[2 * e + 1] : 0);
      }
      if (p.indices !== undefined) read(p.indices).forEach((i) => idx.push(base + i));
      else for (let e = 0; e < P.length / 3; e++) idx.push(base + e);
      const mat = p.material !== undefined ? json.materials[p.material] : null;
      const bt = mat?.pbrMetallicRoughness?.baseColorTexture;
      if (bt && texIndex === null) texIndex = bt.index;
    }
    (node.children || []).forEach((c) => walk(c, world));
  };
  const scene = json.scenes?.[json.scene ?? 0];
  (scene ? scene.nodes : json.nodes.map((_, i) => i)).forEach((ni) => walk(ni, new THREE.Matrix4()));

  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  geometry.setAttribute('normal', new THREE.Float32BufferAttribute(nor, 3));
  geometry.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2));
  geometry.setIndex(idx);
  if (nor.every((x) => x === 0)) geometry.computeVertexNormals();

  let texture = null;
  if (texIndex !== null) {
    const img = json.images[json.textures[texIndex].source];
    const { bytes } = view(img.bufferView);
    const bitmap = await createImageBitmap(new Blob([bytes], { type: img.mimeType || 'image/png' }), { imageOrientation: 'none' });
    texture = new THREE.Texture(bitmap);
    texture.flipY = false;                                                    // glTF puts uv (0, 0) at the top left
    texture.needsUpdate = true;
  }
  return { geometry, texture, info: { primitives: prims, vertices: pos.length / 3, triangles: idx.length / 3, generator: json.asset?.generator || '' } };
}
