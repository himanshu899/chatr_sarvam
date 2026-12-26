// The scanning camera: it stays open while the teacher turns pages, and spots a bad photo at once.
const LONGEST = 1600; // pixels; enough to read handwriting at about 200 KB a page
const LARGER = 3;      // a small photo is made larger, because the readers miss small writing

export async function openCamera(video) {
  const stream = await navigator.mediaDevices.getUserMedia({
    video: { facingMode: "environment", width: { ideal: 1920 }, height: { ideal: 1440 } } });
  video.srcObject = stream;
  await video.play();
  return () => stream.getTracks().forEach((track) => track.stop());
}

function resize(source, width, height, longest, most = 1) {
  const scale = Math.min(most, longest / Math.max(width, height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(width * scale);
  canvas.height = Math.round(height * scale);
  const pen = canvas.getContext("2d", { willReadFrequently: true });
  pen.imageSmoothingQuality = "high";
  pen.drawImage(source, 0, 0, canvas.width, canvas.height);
  return canvas;
}

// Sharp writing has sudden changes from light to dark. Returns "blurry", "dark" or null.
function problem(image, wide, high) {
  const small = resize(image, wide, high, 800), { width, height } = small;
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

// A phone may still be saving a new photo when it hands it over, so reading it is tried again.
async function readFile(file) {
  for (const wait of [400, 1200, 0]) {
    try {
      return new Blob([await file.arrayBuffer()], { type: file.type });
    } catch (error) {
      if (!wait) throw error;
      await new Promise((done) => setTimeout(done, wait));
    }
  }
}

// Returns {blob, problem} from a video, an image file or a picture.
export async function takePhoto(source) {
  if (!(source instanceof Blob)) return shrink(source);
  const file = await readFile(source);
  try {
    return await shrink(await openPhoto(file));
  } catch (error) {
    console.error(error);
    return { blob: file, problem: null }; // some browsers cannot open their own camera's photos (HEIC), but the server can
  }
}

async function shrink(image) {
  const width = image.videoWidth || image.width, height = image.videoHeight || image.height;
  const canvas = resize(image, width, height, LONGEST, LARGER);
  const blob = await new Promise((done, fail) => canvas.toBlob((b) => (b ? done(b) : fail(new Error("no photo"))), "image/jpeg", 0.8));
  return { blob, problem: problem(image, width, height) };
}
