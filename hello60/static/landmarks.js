"use strict";
// 사진에서 눈과 입의 위치를 찾는다. 브라우저 안에서만 계산하고 사진을 내보내지 않는다.
const Landmarks = (() => {
  const HOME = "/static/vendor/mediapipe";
  let finder = null;

  async function load() {
    const { FaceLandmarker } = await import(`${HOME}/vision_bundle.mjs`);
    return FaceLandmarker.createFromOptions(
      { wasmLoaderPath: `${HOME}/vision_wasm_internal.js`, wasmBinaryPath: `${HOME}/vision_wasm_internal.wasm` },
      { baseOptions: { modelAssetPath: `${HOME}/face_landmarker.task`, delegate: "CPU" }, runningMode: "IMAGE", numFaces: 1 },
    );
  }

  return {
    // 못 찾으면 null: 그러면 눈과 입은 움직이지 않고 고갯짓만 한다
    async find(image) {
      try {
        finder ??= load();
        const points = (await finder).detect(image).faceLandmarks[0];
        if (!points) return null;
        const at = (index) => [points[index].x, points[index].y];
        return {
          mouth: [at(61), at(291)], lip: at(14), chin: at(152), nose: at(1),
          eyes: [
            { corners: [at(33), at(133)], top: at(159), bottom: at(145), brow: at(105) },
            { corners: [at(362), at(263)], top: at(386), bottom: at(374), brow: at(334) },
          ],
        };
      } catch (error) {
        finder = null;
        console.warn("얼굴 위치를 찾지 못했어요", error);
        return null;
      }
    },
  };
})();
