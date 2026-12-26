// The scanning camera: it stays open while the teacher turns pages, and spots a bad photo at once.
const LONGEST = 1600; // pixels; enough to read handwriting at about 200 KB a page

export async function openCamera(video) {
  const stream = await navigator.mediaDevices.getUserMedia({
    video: { facingMode: "environment", width: { ideal: 1920 }, height: { ideal: 1440 } } });
  video.srcObject = stream;
  await video.play();
  return () => stream.getTracks().forEach((track) => track.stop());
}

function shrink(source, width, height, longest) {
  const scale = Math.min(1, longest / Math.max(width, height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(width * scale);
  canvas.height = Math.round(height * scale);
  canvas.getContext("2d", { willReadFrequently: true }).drawImage(source, 0, 0, canvas.width, canvas.height);
  return canvas;
}

// Sharp writing has sudden changes from light to dark. Returns "blurry", "dark" or null.
function problem(canvas) {
  const small = shrink(canvas, canvas.width, canvas.height, 800), { width, height } = small;
  const pixels = small.getContext("2d").getImageData(0, 0, width, height).data;
  const grey = new Float32Array(width * height);
  let light = 0;
  for (let n = 0; n < grey.length; n++) {
    grey[n] = 0.3 * pixels[4 * n] + 0.59 * pixels[4 * n + 1] + 0.11 * pixels[4 * n + 2];
    light += grey[n];
  }
  if (light / grey.length < 45) return "dark";
  const edges = [];
  for (let y = 1; y < height - 1; y += 2) {
    for (let x = 1; x < width - 1; x += 2) {
      const n = y * width + x;
      edges.push(Math.abs(4 * grey[n] - grey[n - 1] - grey[n + 1] - grey[n - width] - grey[n + width]));
    }
  }
  edges.sort((a, b) => a - b);
  return edges[Math.floor(edges.length * 0.99)] < BLURRY ? "blurry" : null;
}
const BLURRY = 24; // the strongest 1% of edges; 11 clear pages gave 37 to 125, and the same pages badly blurred gave 7 to 16

// Some phones cannot open a very large photo in one way, but can in the other.
async function openPhoto(file) {
  try {
    return await createImageBitmap(file);
  } catch {
    const image = new Image();
    image.src = URL.createObjectURL(file);
    try {
      await image.decode();
    } finally {
      URL.revokeObjectURL(image.src);
    }
    return image;
  }
}

// Returns {blob, problem} from a video, an image file or a picture.
export async function takePhoto(source) {
  const image = source instanceof Blob ? await openPhoto(source) : source;
  const canvas = shrink(image, image.videoWidth || image.width, image.videoHeight || image.height, LONGEST);
  const blob = await new Promise((done, fail) => canvas.toBlob((b) => (b ? done(b) : fail(new Error("no photo"))), "image/jpeg", 0.8));
  return { blob, problem: problem(canvas) };
}
