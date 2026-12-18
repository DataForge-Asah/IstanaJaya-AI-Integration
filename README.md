---
title: Istana Jaya Ai
emoji: 🏢
colorFrom: pink
colorTo: pink
sdk: gradio
sdk_version: 6.34.0
python_version: '3.12'
app_file: app.py
pinned: false
---

Check out the configuration reference at https://huggingface.co/docs/hub/spaces-config-reference


---

## Deployment Produksi (AWS EC2 Docker)

Service AI (`FastAPI` + `scikit-learn` + `Google Gemini API`) berjalan 24/7 menggunakan `Dockerfile` (`python:3.13-slim`, `--workers 1`, port `8001`) di **AWS EC2** bersama container Backend Laravel dalam satu jaringan Docker Compose (`http://ai:8001`).

### Environment Variables Produksi
- `PORT=8001`
- `GEMINI_API_KEY=<GEMINI_API_KEY>`
- `GEMINI_MODEL=gemini-2.5-flash`
