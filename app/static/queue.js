// Homework photos wait here, on the phone, until the server has them.
function database() {
  return new Promise((done, fail) => {
    const request = indexedDB.open("homework", 1);
    request.onupgradeneeded = () => request.result.createObjectStore("photos", { keyPath: "id" });
    request.onsuccess = () => done(request.result);
    request.onerror = () => fail(request.error);
  });
}

async function run(mode, work) {
  const db = await database();
  try {
    return await new Promise((done, fail) => {
      const transaction = db.transaction("photos", mode);
      const request = work(transaction.objectStore("photos"));
      transaction.oncomplete = () => done(request.result);
      transaction.onerror = transaction.onabort = () => fail(transaction.error);
    });
  } finally {
    db.close();
  }
}

export const removePhoto = (id) => run("readwrite", (store) => store.delete(id));

let owner = null; // the signed-in teacher; on a shared phone each sees and sends only their own photos
export const setOwner = (teacherId) => { owner = teacherId; };

export async function waitingPhotos(studentId) {
  const photos = await run("readonly", (store) => store.getAll());
  return photos.filter((photo) => photo.owner === owner).filter((photo) => studentId === undefined || photo.studentId === studentId).sort((a, b) => a.added - b.added);
}

export async function addPhoto(studentId, blob) {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  const id = [...bytes].map((byte) => byte.toString(16).padStart(2, "0")).join("");
  await run("readwrite", (store) => store.put({ id, owner, studentId, blob, added: Date.now(), refused: false }));
  return id;
}

export let limited = false; // the server said there were too many photos today

let sending = null;

// Send everything that is waiting. Returns {photo id: page id} for what was sent.
export function sendPhotos() {
  sending = (sending ?? Promise.resolve()).catch(() => {}).then(sendAll);
  return sending;
}

async function sendAll() {
  const sent = {};
  limited = false;
  for (const photo of await waitingPhotos()) {
    if (photo.refused) continue;
    let response;
    try {
      // The id lets the server ignore a photo it already has, if its reply was lost.
      response = await fetch(`/api/students/${photo.studentId}/pages`,
        { method: "POST", body: photo.blob, headers: { "X-Upload-Id": photo.id } });
    } catch {
      break; // no internet: keep the rest for later
    }
    if (response.ok) {
      sent[photo.id] = (await response.json()).id;
      await removePhoto(photo.id);
    } else if ([404, 413, 415, 422].includes(response.status)) {
      await run("readwrite", (store) => store.put({ ...photo, refused: true })); // trying again will not help
    } else {
      limited = response.status === 429;
      break;
    }
  }
  return sent;
}
