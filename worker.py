"""RunPod の Pod の中で動く。画像を作り、合言葉つきの場所で配る。"""
import functools, http.server, os, pathlib, threading, traceback

root = pathlib.Path("/tmp/serve")
out = root / os.environ["TOKEN"]
out.mkdir(parents=True, exist_ok=True)


class Handler(http.server.SimpleHTTPRequestHandler):
    def list_directory(self, path):  # ファイル一覧は見せない
        self.send_error(404)


def serve():
    handler = functools.partial(Handler, directory=str(root))
    http.server.ThreadingHTTPServer(("0.0.0.0", 8000), handler).serve_forever()


threading.Thread(target=serve).start()


def status(text):
    (out / "status.txt").write_text(text)


try:
    status("RUNNING")
    import torch
    from diffusers import StableDiffusionXLPipeline

    pipe = StableDiffusionXLPipeline.from_pretrained(
        "stabilityai/stable-diffusion-xl-base-1.0",
        torch_dtype=torch.float16, variant="fp16", use_safetensors=True,
    ).to("cuda")
    count = int(os.environ["COUNT"])
    for i in range(1, count + 1):
        image = pipe(os.environ["PROMPT"], negative_prompt=os.environ["NEGATIVE"],
                     num_inference_steps=30).images[0]
        image.save(out / f"image{i}.png")
    status("DONE")
except Exception:
    traceback.print_exc()
    status("ERROR\n" + traceback.format_exc()[-1500:])
