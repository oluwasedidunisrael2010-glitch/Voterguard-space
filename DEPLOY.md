# Deploy VoterGuard (API + Smaug-AI-Image-Detector) as ONE free Hugging Face Space

1. huggingface.co -> New Space -> SDK **Gradio** -> CPU basic (free) -> create.
2. Upload everything in this folder to the Space (Files -> Add file -> Upload; keep the folder structure).
3. Space -> Settings -> **Variables and secrets** -> add secrets:
   - `JWT_SECRET` (long random string)
   - `BOOTSTRAP_ADMIN_EMAIL`, `BOOTSTRAP_ADMIN_PASSWORD` (your admin login, 12+ chars)
   - `CORS_ORIGINS` (your frontend address, e.g. https://yoursite.netlify.app; add after step 5)
   - optional: `SMAUG_CROPS=1` (faster on CPU), `HF_TOKEN` (only if the model download asks for login)
4. Wait for the build (several minutes: PyTorch + sentence-transformers). The model (~1 GB) downloads in the background
   at startup. API: https://YOURNAME-SPACENAME.hf.space/health/ready  ·  detector UI: .../ai/
5. Frontend: set VITE_API_BASE_URL to the Space URL, `npm run build`, deploy `dist` to Netlify/Vercel, then put that
   address in the `CORS_ORIGINS` secret and restart the Space.

Free-tier limits: files on disk (database, uploads) are erased when the Space restarts or sleeps. The admin account is
recreated from the secrets; other data is not. Add Hugging Face persistent storage (paid) for real data: the app uses
/data automatically when it exists.
