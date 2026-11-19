// Decode a raw RGBA frame with jsQR 1.4.0 (vendor/jsQR.js, Apache 2.0): node scan.cjs file.raw width height
const fs = require('fs')
const lib = require('./vendor/jsQR.js')
const jsQR = typeof lib === 'function' ? lib : lib.default
const [file, w, h] = process.argv.slice(2)
const r = jsQR(new Uint8ClampedArray(fs.readFileSync(file)), +w, +h)
console.log(r ? 'decoded: ' + r.data : 'no code found')
