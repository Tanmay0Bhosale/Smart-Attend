import * as faceapi from '@vladmandic/face-api';

const MODEL_URL = 'https://cdn.jsdelivr.net/npm/@vladmandic/face-api/model';
let loadingPromise;

export function loadFaceModels() {
  if (!loadingPromise) {
    loadingPromise = Promise.all([
      faceapi.nets.ssdMobilenetv1.loadFromUri(MODEL_URL),
      faceapi.nets.faceLandmark68Net.loadFromUri(MODEL_URL),
      faceapi.nets.faceRecognitionNet.loadFromUri(MODEL_URL),
    ]).catch((error) => {
      loadingPromise = null;
      throw new Error(`Could not load face-recognition models: ${error.message}`);
    });
  }
  return loadingPromise;
}

export async function getFaceDescriptor(video) {
  if (!video || !video.videoWidth || !video.videoHeight) {
    throw new Error('Camera is not ready. Please wait a moment.');
  }

  await loadFaceModels();

  const detection = await faceapi
    .detectSingleFace(video, new faceapi.SsdMobilenetv1Options({ minConfidence: 0.55 }))
    .withFaceLandmarks()
    .withFaceDescriptor();

  if (!detection) {
    throw new Error('No clear face detected. Look at the camera in good lighting.');
  }

  return Array.from(detection.descriptor);
}
