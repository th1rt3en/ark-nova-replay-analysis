const fs=require('fs'),v8=require('v8'),{parts,materials}=require('./model.cjs')
fs.writeFileSync('geometry.bin',v8.serialize({parts,materials}))
