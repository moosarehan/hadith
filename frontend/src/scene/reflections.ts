import { HalfFloatType, Mesh, PMREMGenerator, Scene, WebGLCubeRenderTarget, type BufferGeometry, type Camera, type Material, type Object3D, type Texture, type WebGLRenderer } from "three";

export interface Reflections {
  /** An empty stand-in with the same layout as the real reflections. Shaders compiled with it fit both. */
  texture: Texture;
  ready: Promise<unknown>;
  dispose: () => void;
}

/**
 * Starts compiling the shaders that blur the surroundings for reflections. Three.js itself starts
 * each of them only when it is needed and then stops the page until it is done, which costs almost
 * half a second on a small laptop. Here a generator runs with a renderer that draws nothing and only
 * notes the materials. They are compiled beside the page, and the real generator finds them ready.
 */
export function prepareReflections(gl: WebGLRenderer, camera: Camera, resolution: number): Reflections {
  const used = new Map<Material, BufferGeometry>();
  const recorder = new Proxy(gl, {
    get(target, key) {
      if (key === "render") {
        return (object: Object3D) =>
          object.traverse((part) => {
            if (part instanceof Mesh) used.set(part.material as Material, part.geometry as BufferGeometry);
          });
      }
      if (key === "setRenderTarget" || key === "clear") return () => {};
      const value: unknown = Reflect.get(target, key);
      return typeof value === "function" ? (value as (...args: unknown[]) => unknown).bind(target) : value;
    },
    set: () => true,
  });

  const source = new WebGLCubeRenderTarget(resolution, { type: HalfFloatType });
  const generator = new PMREMGenerator(recorder);
  const target = generator.fromCubemap(source.texture);

  const scene = new Scene();
  for (const [material, geometry] of used) scene.add(new Mesh(geometry, material));
  // Shaders that draw into a texture differ from those that draw on the screen.
  const before = gl.getRenderTarget();
  gl.setRenderTarget(target);
  const ready = gl.compileAsync(scene, camera);
  gl.setRenderTarget(before);

  return {
    texture: target.texture,
    ready,
    dispose: () => {
      generator.dispose();
      source.dispose();
      target.dispose();
    },
  };
}
