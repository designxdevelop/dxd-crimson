# Bundled surfaces and lighting

Crimson includes small pictures of these surfaces in `assets/surfaces`. The [sample builder](../../../scripts/render-surface-swatches.mjs) renders the texture picker at 256 × 96 pixels through Baku. Run `node scripts/render-surface-swatches.mjs` from the project root after updating a scan.

## Rock geometry and detail

Both scans were published by [Poly Haven under CC0](https://polyhaven.com/license). The renderer reads these files locally. No account, service or runtime download is required.

- [Boulder 01](https://polyhaven.com/a/boulder_01) by Rico Cilliers. [2K glTF](https://dl.polyhaven.org/file/ph-assets/Models/gltf/2k/boulder_01/boulder_01_2k.gltf), its unmodified `boulder_01.bin`, and the 2K diffuse, AO/roughness/metallic and OpenGL normal JPEGs. `rock.gltf` keeps only the geometry, UVs, normals and local buffer reference. Crimson builds the shader in code so the original maps and the filmmaker's layers coexist.
- [Dark Rock](https://polyhaven.com/a/dark_rock) by Amal Kumar. 2K diffuse, AO/roughness/metallic, height and OpenGL normal JPEGs. The original capture covers approximately 2.4 metres.

The 2K JPEGs use Poly Haven's `Models/jpg/2k/boulder_01/` and `Textures/jpg/2k/dark_rock/` download directories, with original filenames. A new version of either scan should update the affected scene hash in `src/surface_assets.blood`. If changing geometry, also check the triangle budgets in `scene_spec.js` and the linked-mesh tests.

## Surface scans

The additional tileable sets below are downloaded as original JPEGs from [Poly Haven](https://polyhaven.com/license) under CC0. Each set uses four files at `https://dl.polyhaven.org/file/ph-assets/Textures/jpg/{resolution}/{asset}/{asset}_{channel}_{resolution}.jpg`. Channels are `diff` (sRGB), `arm` (ambient occlusion, roughness, metallic), `nor_gl` (OpenGL normal) and `disp` (height). We use the metallic channel for steel.

| Crimson name | Source asset | Resolution | Author |
| --- | --- | --- | --- |
| Walnut veneer | [walnut_veneer](https://polyhaven.com/a/walnut_veneer) | 1k | Jenelle van Heerden |
| Woven jute | [hessian_230](https://polyhaven.com/a/hessian_230) | 1k | colormass and Rico Cilliers |
| Worn plaster | [white_rough_plaster](https://polyhaven.com/a/white_rough_plaster) | 1k | Rob Tuytel |
| Weathered steel | [metal_plate_02](https://polyhaven.com/a/metal_plate_02) | 1k | Rob Tuytel |
| Forest soil | [forrest_ground_03](https://polyhaven.com/a/forrest_ground_03) | 1k | Rob Tuytel |
| Pitted coast rock | [rock_3](https://polyhaven.com/a/rock_3) | 2k | Rob Tuytel |
| Ochre cliff | [rock_06](https://polyhaven.com/a/rock_06) | 1k | Rob Tuytel |

The renderer reads these files on demand, once per image and color space per scene. `hessian_230` retains the source aspect ratio of 1024 × 1018. The layout uses the nominal width of each capture as its approximate square repeat. See [SHA256SUMS](SHA256SUMS) for the exact versions packaged. Bump the corresponding cache version when changing a scan.

## Lighting captures

Both Radiance RGBE files are original 1K [CC0](https://polyhaven.com/license) equirectangular maps. The renderer uses the linear radiance for light, shadows and reflections. The map stays out of the camera unless the shot asks for it.

- `studio_window.hdr` is [Photo Studio Loft Hall](https://polyhaven.com/a/photo_studio_loft_hall) by Sergej Majboroda. [Source](https://dl.polyhaven.org/file/ph-assets/HDRIs/hdr/1k/photo_studio_loft_hall_1k.hdr) SHA-256 `2243ac7b3418e0f4ade3a39ebf29856e6c581134ce8e557d9e6464ff15459513`.
- `coastal_dusk.hdr` is [The Sky Is On Fire](https://polyhaven.com/a/the_sky_is_on_fire) by Greg Zaal. [Source](https://dl.polyhaven.org/file/ph-assets/HDRIs/hdr/1k/the_sky_is_on_fire_1k.hdr) SHA-256 `27504c5dd20ffc8490537b152860b80ec9c2bf2832ab28ebd2b6e9f475627411`.
