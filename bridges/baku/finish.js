// Scene-linear finishing ahead of the camera's display transform. Each pass
// creates editable compositor nodes. No authored field is a node name or code.
import { hex } from './stage.js';

function grade(g, image, p) {
  if (p.slope || p.power || p.offset) {
    const balance = g.n('CompositorNodeColorBalance', { Image: image, Type: 'Offset/Power/Slope (ASC-CDL)' });
    for (const input of balance.inputs) {
      if (input.type !== 'RGBA') continue;
      const value = p[input.name.toLowerCase()];
      if (value) input.default_value = [...value, 1];
    }
    image = balance.outputs[0];
  }
  if (p.hue || p.saturation !== undefined) {
    image = g.n('CompositorNodeHueSat', {
      Image: image, Hue: 0.5 + (p.hue ?? 0) / 360, Saturation: p.saturation ?? 1,
    }).outputs[0];
  }
  return image;
}

function luminance(g, image) {
  return g.n('CompositorNodeRGBToBW', { Image: image }).outputs[0];
}

function palette(g, image, p) {
  const fac = g.range(luminance(g, image), ...(p.range ?? [0, 1]));
  const ramp = g.n('ValToRGB', { Factor: fac });
  const colors = ramp.color_ramp;
  colors.interpolation = ({ smooth: 'EASE', linear: 'LINEAR', step: 'CONSTANT' })[p.interpolation ?? 'linear'];
  for (let i = 0; i < p.stops.length; ++i) {
    const [at, color] = p.stops[i];
    const slot = i === 0 ? colors.elements[0] : i === p.stops.length - 1
      ? colors.elements[colors.elements.length - 1] : colors.elements.new(at);
    slot.position = at;
    slot.color = hex(color);
  }
  return ramp.outputs[0];
}

function ink(g, image, p) {
  const edge = g.n('CompositorNodeFilter', { Image: image, Type: 'Sobel' }).outputs[0];
  const mask = g.range(luminance(g, edge), ...(p.range ?? [0.02, 0.18]), 0, 1, true);
  return g.mix(mask, image, hex(p.color));
}

function vignette(g, image, p) {
  const coord = g.n('CompositorNodeImageCoordinates', { Image: image }).outputs.get('Normalized');
  const center = [...(p.center ?? [0.5, 0.5]), 0];
  const distance = g.vec('DISTANCE', coord, center);
  const ev = g.range(distance, ...(p.range ?? [0.2, 0.68]), 0, p.stops, true);
  return g.n('CompositorNodeExposure', { Image: image, Exposure: ev }).outputs[0];
}

function grain(stage, g, image, p) {
  // Sensor-space grain stays registered to the full frame. Pixel coordinates
  // include the actual probe resolution. A fixed seed keeps retries identical.
  const pixel = g.n('CompositorNodeImageCoordinates', { Image: image }).outputs.get('Pixel');
  const at = g.vec('SCALE', pixel, undefined, 1 / (p.size ?? 1.1));
  const tick = g.n('Value').outputs[0];
  stage.flow(g.tree, tick, p.still ? 0 : 73);
  const phase = g.math('ADD', tick, ((p.seed ?? stage.scene.cycles.seed) % 997) + 0.17);
  const noise = g.n('TexNoise', { Vector: at, W: phase, Scale: 1, Detail: 0 }, { noise_dimensions: '4D' });
  const energy = g.math('MULTIPLY_ADD', noise.outputs[0], p.amount * 2, 1 - p.amount);
  return g.mix(1, image, energy, 'MULTIPLY');
}

export function composite(stage, g, image, passes) {
  if (!passes?.length) return image;
  // Through replaces transparent areas with the next take after this stack.
  const alpha = stage.through && g.n('CompositorNodeSeparateColor', { Image: image }).outputs.get('Alpha');
  if (alpha) image = g.n('CompositorNodePremulKey', { Image: image, Type: 'To Straight' }).outputs[0];
  for (const p of passes) {
    const input = image;
    if (p.mix === 0) continue;
    switch (p.type) {
      case 'grade': image = grade(g, image, p); break;
      case 'palette': image = palette(g, image, p); break;
      case 'posterize': image = g.n('CompositorNodePosterize', { Image: image, Steps: p.levels }).outputs[0]; break;
      case 'ink': image = ink(g, image, p); break;
      case 'vignette': image = vignette(g, image, p); break;
      case 'grain': image = grain(stage, g, image, p); break;
      default: throw new Error('Unknown finishing pass.');
    }
    if (p.mix !== undefined && p.mix !== 1) image = g.mix(p.mix, input, image);
  }
  if (!alpha) return image;
  const matte = g.n('CompositorNodeSetAlpha', { Image: image, Alpha: alpha, Type: 'Replace Alpha' });
  return g.n('CompositorNodePremulKey', { Image: matte.outputs[0], Type: 'To Premultiplied' }).outputs[0];
}
