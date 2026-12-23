// Photographs the front and back of a card, uploads them and shows the verdict.

const LONGEST_SIDE = 2560; // px; keeps both photos within the 3 MB upload target
const JPEG_QUALITY = 0.85;

const TEXT = {
  START: ["Photograph the front and back of the NID card.", "এনআইডি কার্ডের সামনের ও পেছনের ছবি তুলুন।"],
  FRONT: ["Fit the front of the card in the frame", "কার্ডের সামনের দিক ফ্রেমের মধ্যে রাখুন"],
  BACK: ["Turn the card over and fit the back in the frame", "কার্ড উল্টে পেছনের দিক ফ্রেমের মধ্যে রাখুন"],
  SENDING: ["Checking the card…", "কার্ড যাচাই করা হচ্ছে…"],

  AUTHENTIC: ["The card passed the check.", "কার্ডটি যাচাইয়ে উত্তীর্ণ হয়েছে।"],
  MANUAL_REVIEW: ["A person needs to review this card.", "একজন কর্মী এই কার্ডটি পর্যালোচনা করবেন।"],
  REJECT: ["The card did not pass the check.", "কার্ডটি যাচাইয়ে উত্তীর্ণ হয়নি।"],
  CAPTURE_RETRY: ["The photos were not clear enough. Take them again.", "ছবি যথেষ্ট স্পষ্ট নয়। আবার তুলুন।"],

  CAMERA_BLOCKED: ["Allow camera access in the browser, then try again.", "ব্রাউজারে ক্যামেরার অনুমতি দিয়ে আবার চেষ্টা করুন।"],
  CAMERA_FAILED: ["The camera could not be opened.", "ক্যামেরা চালু করা যায়নি।"],
  HTTPS_NEEDED: ["The camera only works over a secure (HTTPS) address.", "ক্যামেরা শুধু নিরাপদ (HTTPS) ঠিকানায় কাজ করে।"],
  UNREADABLE_PHOTO: ["A photo could not be read. Take them again.", "একটি ছবি পড়া যায়নি। আবার তুলুন।"],
  REQUEST_TOO_LARGE: ["The photos are too large. Take them again.", "ছবির আকার বেশি বড়। আবার তুলুন।"],
  QUEUE_FULL: ["The service is busy. Try again in a moment.", "সার্ভার ব্যস্ত। একটু পরে আবার চেষ্টা করুন।"],
  RATE_LIMITED: ["Too many tries. Wait a minute, then try again.", "অনেকবার চেষ্টা করা হয়েছে। এক মিনিট পরে আবার চেষ্টা করুন।"],
  SEND_FAILED: ["The photos could not be sent. Try again.", "ছবি পাঠানো যায়নি। আবার চেষ্টা করুন।"],
};
const BUTTON = {
  OPEN: "Open camera · ক্যামেরা খুলুন",
  SHOOT: "Take photo · ছবি তুলুন",
  AGAIN: "Start again · আবার শুরু করুন",
  RESEND: "Try again · আবার চেষ্টা করুন",
};

const element = (id) => document.getElementById(id);
const video = element("video");

function showText(target, key) {
  const [english, bangla] = TEXT[key];
  const translated = document.createElement("span");
  translated.lang = "bn";
  translated.textContent = bangla;
  target.replaceChildren(english, document.createElement("br"), translated);
}

function showPanel(key, label, action) {
  element("camera").hidden = true;
  element("panel").hidden = false;
  showText(element("message"), key);
  element("action").hidden = !label;
  element("action").textContent = label ?? "";
  element("action").onclick = action;
}

const REAR = { facingMode: { ideal: "environment" } };

async function openCamera(choice) {
  if (!navigator.mediaDevices) throw new Error("HTTPS_NEEDED");
  closeCamera(); // phones cannot open two cameras at once
  video.srcObject = await navigator.mediaDevices.getUserMedia({
    video: { ...choice, width: { ideal: 1920 }, height: { ideal: 1080 } },
  });
  await video.play();
}

function closeCamera() {
  video.srcObject?.getTracks().forEach((track) => track.stop());
}

async function cameras() {
  return (await navigator.mediaDevices.enumerateDevices()).filter((device) => device.kind === "videoinput");
}

// Some phones open a lens that cannot focus on a card this close.
async function switchLens() {
  element("lens").disabled = element("shutter").disabled = true;
  try {
    const ids = (await cameras()).map((camera) => camera.deviceId);
    const current = video.srcObject.getVideoTracks()[0].getSettings().deviceId;
    await openCamera({ deviceId: { exact: ids[(ids.indexOf(current) + 1) % ids.length] } });
  } catch (error) {
    console.error(error);
    await openCamera(REAR).catch(() => showPanel("CAMERA_FAILED", BUTTON.RESEND, capture));
  }
  element("lens").disabled = element("shutter").disabled = false;
}

async function takePhoto() {
  const [track] = video.srcObject.getVideoTracks();
  let source = video;
  if ("ImageCapture" in window) {
    try {
      source = await createImageBitmap(await new ImageCapture(track).takePhoto());
    } catch {
      // Some cameras refuse full-resolution photos; the video frame still works.
    }
  }
  const width = source.videoWidth ?? source.width;
  const height = source.videoHeight ?? source.height;
  const scale = Math.min(1, LONGEST_SIDE / Math.max(width, height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(width * scale);
  canvas.height = Math.round(height * scale);
  canvas.getContext("2d").drawImage(source, 0, 0, canvas.width, canvas.height);
  source.close?.();
  const photo = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", JPEG_QUALITY));
  if (!photo) throw new Error("the photo could not be encoded");
  return photo;
}

async function photograph(side) {
  const shutter = element("shutter");
  showText(element("prompt"), side);
  shutter.textContent = BUTTON.SHOOT;
  shutter.disabled = false;
  await new Promise((resolve) => (shutter.onclick = resolve));
  shutter.disabled = true;
  element("lens").disabled = true;
  const photo = await takePhoto();
  element("lens").disabled = false;
  return photo;
}

async function capture() {
  element("panel").hidden = true;
  element("camera").hidden = false;
  element("shutter").disabled = true;
  element("lens").hidden = true;
  try {
    await openCamera(REAR);
    element("lens").hidden = (await cameras()).length < 2;
    element("lens").disabled = false;

    const photos = new FormData();
    photos.append("front", await photograph("FRONT"), "front.jpg");
    photos.append("back", await photograph("BACK"), "back.jpg");
    send(photos);
  } catch (error) {
    console.error(error);
    const key = { NotAllowedError: "CAMERA_BLOCKED" }[error.name] ?? error.message;
    showPanel(key in TEXT ? key : "CAMERA_FAILED", BUTTON.RESEND, capture);
  } finally {
    closeCamera();
  }
}

async function send(photos) {
  showPanel("SENDING");
  let problem = "SEND_FAILED";
  try {
    const response = await fetch("/v1/verifications", { method: "POST", body: photos });
    const answer = await response.json();
    if (response.ok) return showPanel(answer.verdict, BUTTON.AGAIN, capture);
    if (answer.detail in TEXT) problem = answer.detail;
  } catch (error) {
    console.error(error);
  }
  // A busy or unreachable server gets the same photos again.
  const retake = ["UNREADABLE_PHOTO", "REQUEST_TOO_LARGE"].includes(problem);
  showPanel(problem, retake ? BUTTON.AGAIN : BUTTON.RESEND, retake ? capture : () => send(photos));
}

// Also fires when the phone is turned.
video.onresize = () => element("camera").style.setProperty("--ratio", video.videoWidth / video.videoHeight);
element("lens").onclick = switchLens;
showPanel("START", BUTTON.OPEN, capture);
