"""RunPod の Pod の中で動く。ComfyUI で画像を作り、合言葉つきの場所で配る。"""
import functools, http.server, json, os, pathlib, random, shutil, subprocess, threading, time, traceback, urllib.request

CKPT = "RealVisXL_V5.0_fp16.safetensors"
CKPT_URL = "https://huggingface.co/SG161222/RealVisXL_V5.0/resolve/main/" + CKPT
COMFY_TAG = "v0.50.0"
COMFY = pathlib.Path(os.environ.get("COMFY_DIR", "/tmp/ComfyUI"))
API = os.environ.get("COMFY_API", "http://127.0.0.1:8188")
COUNT = 4
# どんな指示を入れても必ず足す言葉（大人・服あり）
ALWAYS = ", adult woman, fully clothed"
NEVER = ", child, teenager, underage, nude, nsfw"

root = pathlib.Path("/tmp/serve")
out = root / os.environ["TOKEN"]
out.mkdir(parents=True, exist_ok=True)


class Handler(http.server.SimpleHTTPRequestHandler):
    def list_directory(self, path):  # ファイル一覧は見せない
        self.send_error(404)


def serve():
    handler = functools.partial(Handler, directory=str(root))
    http.server.ThreadingHTTPServer(("0.0.0.0", 8000), handler).serve_forever()


def status(text):
    (out / "status.txt").write_text(text)
    print(text, flush=True)


def call(path, body=None):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(API + path, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as res:
        return json.loads(res.read())


def setup():
    status("ComfyUI を準備中")
    subprocess.run(["git", "clone", "--depth", "1", "--branch", COMFY_TAG,
                    "https://github.com/comfyanonymous/ComfyUI", str(COMFY)], check=True)
    subprocess.run(["python3", "-m", "pip", "install", "--break-system-packages",
                    "-r", str(COMFY / "requirements.txt")], check=True)
    status("モデルをダウンロード中（約7GB）")
    subprocess.run(["wget", "-nv", "--tries=3", "-O",
                    str(COMFY / "models" / "checkpoints" / CKPT), CKPT_URL], check=True)


def workflow(prompt, negative):
    return {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": CKPT}},
        "2": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["1", 1]}},
        "3": {"class_type": "CLIPTextEncode", "inputs": {"text": negative, "clip": ["1", 1]}},
        "4": {"class_type": "EmptyLatentImage",
              "inputs": {"width": 832, "height": 1216, "batch_size": COUNT}},
        "5": {"class_type": "KSampler", "inputs": {
            "model": ["1", 0], "positive": ["2", 0], "negative": ["3", 0], "latent_image": ["4", 0],
            "seed": random.randrange(2**32), "steps": 30, "cfg": 5.0,
            "sampler_name": "dpmpp_2m", "scheduler": "karras", "denoise": 1.0}},
        "6": {"class_type": "VAEDecode", "inputs": {"samples": ["5", 0], "vae": ["1", 2]}},
        "7": {"class_type": "SaveImage", "inputs": {"images": ["6", 0], "filename_prefix": "img"}},
    }


def generate():
    comfy = subprocess.Popen(["python3", "main.py", "--listen", "127.0.0.1", "--port", "8188"], cwd=COMFY)
    for _ in range(120):
        if comfy.poll() is not None:
            raise RuntimeError("ComfyUI が起動に失敗しました")
        try:
            call("/system_stats")
            break
        except OSError:
            time.sleep(2)
    else:
        raise RuntimeError("ComfyUI が起動しません")
    status("画像を生成中")
    job = call("/prompt", {"prompt": workflow(os.environ["PROMPT"] + ALWAYS,
                                              os.environ.get("NEGATIVE", "") + NEVER)})["prompt_id"]
    for _ in range(300):
        done = call("/history/" + job).get(job)
        if done:
            break
        time.sleep(2)
    else:
        raise RuntimeError("生成が10分で終わりません")
    if done.get("status", {}).get("status_str") == "error":
        raise RuntimeError(json.dumps(done["status"])[-1500:])
    images = done["outputs"]["7"]["images"]
    if len(images) != COUNT:
        raise RuntimeError(f"画像が{len(images)}枚しかありません")
    for i, image in enumerate(images, 1):
        shutil.copy(COMFY / "output" / image["subfolder"] / image["filename"], out / f"image{i}.png")
    comfy.terminate()


if __name__ == "__main__":
    threading.Thread(target=serve).start()
    try:
        setup()
        generate()
        status("DONE")
    except Exception:
        traceback.print_exc()
        status("ERROR\n" + traceback.format_exc()[-1500:])
