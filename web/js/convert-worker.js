// 后台线程：加载 Pyodide（浏览器里的 Python）和 numpy、Pillow，运行桌面版的 converter.py。
// 放在后台线程里，转换时页面不会卡住。
// Pyodide 放在我们自己的网站上（pyodide/ 文件夹，build_web.py 放进去的），不用 jsDelivr：
// jsDelivr 在中国大陆经常连不上。

const PYODIDE_URL = new URL("../pyodide/", self.location).href;
const PYTHON_FILES = [
  "colornumber/__init__.py",
  "colornumber/core/__init__.py",
  "colornumber/core/picture.py",
  "colornumber/core/converter.py",
  "colornumber/core/anime.py",
  "colornumber/core/vision.py",
  "web_convert.py",
];

let ready = null;
let loaded = false;
let pyodide = null;

function progress(stage) {
  postMessage({ type: "progress", stage });
}

async function setup() {
  progress("python");
  importScripts(`${PYODIDE_URL}pyodide.js`);
  pyodide = await loadPyodide({ indexURL: PYODIDE_URL });
  progress("packages");
  await pyodide.loadPackage(["numpy", "pillow"]);
  progress("code");
  const home = "/home/pyodide/";
  for (const name of PYTHON_FILES) {
    const response = await fetch(`../py/${name}`);
    const text = await response.text();
    pyodide.FS.mkdirTree(home + name.split("/").slice(0, -1).join("/"));
    pyodide.FS.writeFile(home + name, text);
  }
  pyodide.runPython(`import sys\nif "${home}" not in sys.path: sys.path.insert(0, "${home}")\nimport web_convert`);
  loaded = true;
  progress("ready");
}

// ---------------------------------------------------------------- 动漫脸识别

// 两个小模型由 onnxruntime-web 运行，第一次用到时才下载。准备图片和看懂结果用的是电脑版的 Python 代码。
const ORT_URL = new URL("../ort/", self.location).href;
const MODEL_URL = new URL("../models/", self.location).href;
let recognizer = null;

async function setupRecognizer() {
  if (!self.ort) importScripts(`${ORT_URL}ort.wasm.min.js`);
  ort.env.wasm.wasmPaths = ORT_URL;
  ort.env.wasm.numThreads = 1;              // 多线程需要特别的网站设置，GitHub Pages 没有
  ort.env.logLevel = "error";
  const [face, landmarks] = await Promise.all(["anime_face.onnx", "anime_landmarks.onnx"].map(async (name) => {
    const response = await fetch(MODEL_URL + name);
    if (!response.ok) throw new Error(`${name}: ${response.status}`);
    return new Uint8Array(await response.arrayBuffer());
  }));
  return { face: await ort.InferenceSession.create(face), landmarks: await ort.InferenceSession.create(landmarks) };
}

// 运行一个模型。pixels 是 Python 里的 numpy 数组，返回每个结果的 [数字, 形状]
async function runModel(session, pixels) {
  const buffer = pixels.getBuffer("f32");
  const input = new ort.Tensor("float32", buffer.data.slice(), [...buffer.shape]);
  buffer.release();
  pixels.destroy();
  const results = await session.run({ [session.inputNames[0]]: input });
  return session.outputNames.map((name) => [results[name].data, [...results[name].dims]]);
}

async function findFaces(module) {
  const { face, landmarks } = await recognizer;
  const outputs = pyodide.toPy(await runModel(face, module.face_input()));
  const count = module.read_boxes(outputs);
  outputs.destroy();
  for (let i = 0; i < count; i++) {
    const result = pyodide.toPy(await runModel(landmarks, module.landmark_input(i)));
    module.read_face(i, result);
    result.destroy();
  }
  return JSON.parse(module.finish());
}

// ---------------------------------------------------------------- 请求

// 一个一个地做，免得识别到一半时换了照片
let queue = Promise.resolve();

onmessage = async (event) => {
  if (event.data.action === "analyze") {
    // 先下载识别工具，这时不用排队：下载得再慢也不影响转换
    try {
      if (!recognizer) recognizer = setupRecognizer();
      await recognizer;
    } catch (error) {
      recognizer = null;                   // 没网时下次重新试
      postMessage({ id: event.data.id, error: String(error && error.message ? error.message : error) });
      return;
    }
  }
  queue = queue.then(() => handle(event.data));
};

async function handle({ id, action, data }) {
  try {
    if (!ready) ready = setup();
    await ready;
    const module = pyodide.pyimport("web_convert");
    let result;
    if (action === "load") {
      pyodide.FS.writeFile("/tmp/photo", new Uint8Array(data));
      result = JSON.parse(module.load("/tmp/photo"));
    } else if (action === "convert") {
      result = JSON.parse(module.convert(JSON.stringify(data)));
    } else if (action === "recommend") {
      result = module.recommend(JSON.stringify(data));
    } else if (action === "analyze") {
      result = await findFaces(module);
    } else if (action === "warmup") {
      result = true;
    }
    postMessage({ id, result });
  } catch (error) {
    if (!loaded) ready = null;           // 加载失败（比如没网）时，下次重新试
    postMessage({ id, error: String(error && error.message ? error.message : error) });
  }
}
