import { readdir, stat, writeFile } from 'node:fs/promises';
import { join } from 'node:path';
import { NodeIO, PropertyType } from '@gltf-transform/core';
import { ALL_EXTENSIONS, EXTTextureWebP } from '@gltf-transform/extensions';
import { dedup, listTextureSlots } from '@gltf-transform/functions';
import sharp from 'sharp';

const directory = process.argv[2];
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS);
const files = (await readdir(directory)).filter(name => name.endsWith('.glb')).sort();
if (!files.length) throw new Error(`No preview GLBs in ${directory}`);

// Model textures and the Python image pass share the memory budget.
const workers = 2;
await Promise.all(Array.from({ length: workers }, async (_, worker) => {
  for (let i = worker; i < files.length; i += workers) {
    const path = join(directory, files[i]);
    const { size } = await stat(path);
    const document = await io.read(path);
    await document.transform(dedup({ propertyTypes: [PropertyType.ACCESSOR] }));
    for (const texture of document.getRoot().listTextures()) {
      const slots = listTextureSlots(texture);
      const normal = slots.some(slot => /normal/i.test(slot));
      // Scalar specular uses alpha. Other data maps must retain their channel values.
      const data = slots.some(slot => /occlusion|metallicRoughness|thickness|anisotropy|iridescence/i.test(slot));
      const image = texture.getImage();
      if (!image) throw new Error(`Missing texture ${texture.getName()} in ${path}`);
      const encoded = await sharp(image).webp({
        quality: normal && !data ? 60 : 92,
        nearLossless: normal && !data,
        lossless: data,
        alphaQuality: 100,
        exact: true,
        effort: 6,
      }).toBuffer();
      texture.setImage(encoded).setMimeType('image/webp');
    }
    document.createExtension(EXTTextureWebP).setRequired(true);
    const compressed = await io.writeBinary(document);
    if (compressed.byteLength >= size) throw new Error(`Preview GLB grew: ${path}`);
    await writeFile(path, compressed);
    console.log(`${files[i]}: ${size} -> ${compressed.byteLength}`);
  }
}));
