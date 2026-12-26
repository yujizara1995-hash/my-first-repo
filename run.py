"""GitHub Actions で動く。Pod を作る → 画像を受け取る → Pod を削除する。"""
import base64, json, os, pathlib, secrets, signal, sys, time, urllib.error, urllib.request

API = os.environ.get("RUNPOD_API", "https://api.runpod.io/v2")
PROXY = os.environ.get("RUNPOD_PROXY", "https://{id}-8000.proxy.runpod.net")
KEY = os.environ["RUNPOD_API_KEY"]
NAME = "imggen-" + os.environ.get("GITHUB_RUN_ID", "local")
IMAGE = "runpod/pytorch:1.0.2-cu1281-torch280-ubuntu2404"
GPUS = ["NVIDIA GeForce RTX 4090", "NVIDIA GeForce RTX 3090",
        "NVIDIA RTX A5000", "NVIDIA RTX A4500"]
WAIT_SECONDS = 25 * 60


def request(url, method="GET", body=None, auth=False):
    headers = {"User-Agent": "imggen/1.0"}
    if auth:
        headers["Authorization"] = "Bearer " + KEY
    if body is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(body).encode()
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=60) as res:
        return res.read()


def cleanup(prefix):
    """名前が prefix で始まる Pod をすべて削除する。失敗したら例外。"""
    for attempt in range(5):
        try:
            pods = json.loads(request(API + "/pods", auth=True))["pods"]
            targets = [p for p in pods if p.get("name", "").startswith(prefix)]
            for p in targets:
                request(f"{API}/pods/{p['id']}", "DELETE", auth=True)
                print("Pod を削除しました:", p["id"], flush=True)
            return
        except Exception as e:
            print("削除に失敗、再試行します:", e, flush=True)
            time.sleep(10)
    sys.exit("【要確認】Pod を削除できませんでした。RunPod の Pods 画面で手動で削除してください。")


def create_pod(token):
    code = base64.b64encode(pathlib.Path(__file__).with_name("worker.py").read_bytes()).decode()
    start = (
        # 保険: 何があっても30分後に Pod が自分を削除する
        "(sleep 1800; runpodctl pod delete $RUNPOD_POD_ID || runpodctl remove pod $RUNPOD_POD_ID) & "
        "echo $WORKER | base64 -d > /tmp/worker.py; "
        "python3 -m pip install --break-system-packages diffusers transformers accelerate safetensors; "
        "python3 /tmp/worker.py; sleep infinity"
    )
    env = {"TOKEN": token, "WORKER": code,
           "PROMPT": os.environ["PROMPT"],
           "NEGATIVE": os.environ.get("NEGATIVE", ""),
           "COUNT": os.environ.get("COUNT", "1")}
    for gpu in GPUS:
        body = {"name": NAME, "image": IMAGE, "cloud": "SECURE", "disk": 40,
                "gpu": {"id": gpu, "count": 1, "minCudaVersion": "12.8"},
                "ports": ["8000/http"], "env": env, "cmd": ["bash", "-c", start]}
        try:
            pod = json.loads(request(API + "/pods", "POST", body, auth=True))
            print(f"Pod を起動しました: {pod['id']} ({gpu})", flush=True)
            return pod["id"]
        except urllib.error.HTTPError as e:
            detail = e.read().decode(errors="replace")[:500]
            print(f"{gpu} は使えません: HTTP {e.code} {detail}", flush=True)
            if e.code in (401, 403):
                sys.exit("APIキーが正しくないか、権限がありません。")
    sys.exit("使える GPU がありませんでした。時間をおいて試してください。")


def main():
    def stop(*_):
        sys.exit("中止されました。")
    signal.signal(signal.SIGTERM, stop)
    token = secrets.token_urlsafe(24)
    try:
        base = PROXY.format(id=create_pod(token)) + "/" + token
        deadline = time.time() + WAIT_SECONDS
        while time.time() < deadline:
            try:
                status = request(base + "/status.txt").decode()
            except Exception:
                status = "起動準備中"
            print("状態:", status, flush=True)
            if status.startswith("ERROR"):
                sys.exit("画像の生成に失敗しました。")
            if status == "DONE":
                break
            time.sleep(int(os.environ.get("POLL", "20")))
        else:
            sys.exit("時間切れです。")
        out = pathlib.Path("images")
        out.mkdir(exist_ok=True)
        for i in range(1, int(os.environ.get("COUNT", "1")) + 1):
            (out / f"image{i}.png").write_bytes(request(f"{base}/image{i}.png"))
        print("画像を保存しました。")
    finally:
        cleanup(NAME)


if __name__ == "__main__":
    if sys.argv[1:] == ["cleanup"]:
        cleanup(NAME)
    elif sys.argv[1:] == ["cleanup-all"]:
        cleanup("imggen-")
    else:
        main()
