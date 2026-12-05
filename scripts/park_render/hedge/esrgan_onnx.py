"""Build an ONNX graph of RRDBNet (Real-ESRGAN x2plus) from its .pth, without torch (used by hedge_2x.py). python esrgan_onnx.py MODEL.pth OUT.onnx"""
import sys, zipfile, pickle, numpy as np, onnx
from onnx import helper, TensorProto, numpy_helper
src, dst = sys.argv[1], sys.argv[2]
z = zipfile.ZipFile(src); root = z.namelist()[0].split('/')[0]
DT = {'FloatStorage': np.float32, 'HalfStorage': np.float16}
class Storage:
    def __init__(self, key, dtype): self.key, self.dtype = key, dtype
def rebuild(storage, offset, size, stride, *a):
    buf = np.frombuffer(z.read(f'{root}/data/{storage.key}'), storage.dtype)
    n = int(np.prod(size)) if size else 1
    arr = np.lib.stride_tricks.as_strided(buf[offset:], shape=tuple(size), strides=tuple(s * buf.itemsize for s in stride)) if size else buf[offset:offset + 1].reshape(())
    return np.array(arr, np.float32)
class U(pickle.Unpickler):
    def find_class(self, mod, name):
        if name == '_rebuild_tensor_v2': return rebuild
        if name.endswith('Storage'): return name
        if mod == 'collections' and name == 'OrderedDict':
            import collections; return collections.OrderedDict
        if name == '_rebuild_parameter': return lambda d, *a: d
        return super().find_class(mod, name)
    def persistent_load(self, pid):
        _, typ, key, loc, n = pid
        return Storage(key, DT.get(typ if isinstance(typ, str) else typ, np.float32))
sd = U(z.open(f'{root}/data.pkl')).load()
sd = sd.get('params_ema', sd.get('params', sd))
nodes, inits = [], []
def W(name):
    inits.append(numpy_helper.from_array(sd[name + '.weight'], name + '.weight')); inits.append(numpy_helper.from_array(sd[name + '.bias'], name + '.bias'))
k = [0]
def t(): k[0] += 1; return f't{k[0]}'
def conv(x, name):
    W(name); o = t(); nodes.append(helper.make_node('Conv', [x, name + '.weight', name + '.bias'], [o], pads=[1, 1, 1, 1], kernel_shape=[3, 3])); return o
def lrelu(x): o = t(); nodes.append(helper.make_node('LeakyRelu', [x], [o], alpha=0.2)); return o
def cat(xs): o = t(); nodes.append(helper.make_node('Concat', xs, [o], axis=1)); return o
def const(v):
    n = f'c{len(inits)}'; inits.append(numpy_helper.from_array(np.array(v, np.float32), n)); return n
def mul(x, v): o = t(); nodes.append(helper.make_node('Mul', [x, const(v)], [o])); return o
def add(a, b): o = t(); nodes.append(helper.make_node('Add', [a, b], [o])); return o
def up(x):
    o = t(); s = const([1, 1, 2, 2]); nodes.append(helper.make_node('Resize', [x, '', s], [o], mode='nearest')); return o
x = 'input'
f = t(); nodes.append(helper.make_node('SpaceToDepth', [x], [f], blocksize=2))   # pixel_unshuffle (channel order differs: fixed below)
feat = conv(f, 'conv_first'); h = feat
for b in range(23):
    inp = h
    for r in (1, 2, 3):
        p = f'body.{b}.rdb{r}'; xs = [inp]
        for c in range(1, 5): xs.append(lrelu(conv(cat(xs) if len(xs) > 1 else xs[0], f'{p}.conv{c}')))
        x5 = conv(cat(xs), f'{p}.conv5'); inp = add(mul(x5, 0.2), inp)
    h = add(mul(inp, 0.2), h)
h = add(conv(h, 'conv_body'), feat)
h = lrelu(conv(up(h), 'conv_up1')); h = lrelu(conv(up(h), 'conv_up2'))
out = conv(lrelu(conv(h, 'conv_hr')), 'conv_last')
nodes.append(helper.make_node('Identity', [out], ['output']))
# torch pixel_unshuffle orders channels c*4 + (dy*2+dx); ONNX SpaceToDepth orders (dy*2+dx)*C + c: permute conv_first's input channels
w = sd['conv_first.weight']; perm = [c * 4 + j for j in range(4) for c in range(3)]
for i in inits:
    if i.name == 'conv_first.weight': i.CopyFrom(numpy_helper.from_array(w[:, perm], 'conv_first.weight'))
g = helper.make_graph(nodes, 'rrdb', [helper.make_tensor_value_info('input', TensorProto.FLOAT, [1, 3, None, None])], [helper.make_tensor_value_info('output', TensorProto.FLOAT, [1, 3, None, None])], inits)
m = helper.make_model(g, opset_imports=[helper.make_opsetid('', 17)]); m.ir_version = 8
onnx.save(m, dst); print('ok', len(nodes), sd['conv_first.weight'].shape)
