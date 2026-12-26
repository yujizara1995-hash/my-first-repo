# my-first-repo

iPhone だけで、RunPod の GPU を使って画像を作る仕組みです。

## 準備（最初の1回）
Settings → Secrets and variables → Actions → New repository secret

- Name: `RUNPOD_API_KEY`
- Secret: RunPod の API キー

## 使い方
Actions → 「画像を作る」 → Run workflow。
終わったら実行結果のページの Artifacts にある `images` をダウンロードします。

## 止めたいとき
Actions → 「緊急停止」 → Run workflow。そのあと RunPod の Pods 画面も確認してください。
