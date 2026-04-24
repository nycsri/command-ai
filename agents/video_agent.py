import asyncio
import os
import numpy as np
from scipy.io import wavfile
from moviepy import VideoClip, AudioFileClip

# ── GPU detection ──────────────────────────────────────────────────────────────

def _gpu_available() -> bool:
    try:
        import torch
        return torch.cuda.is_available()
    except Exception:
        return False


# ── Theme detection ────────────────────────────────────────────────────────────

_THEMES = {
    "ocean":   ["ocean", "sea", "wave", "water", "beach", "coral", "marine", "underwater"],
    "space":   ["space", "star", "planet", "galaxy", "cosmos", "moon", "solar", "orbit", "asteroid"],
    "fire":    ["fire", "flame", "volcano", "heat", "lava", "burn", "blaze"],
    "forest":  ["forest", "tree", "nature", "jungle", "leaf", "green", "woodland", "plant"],
    "city":    ["city", "urban", "street", "building", "traffic", "metropolis", "skyscraper"],
    "music":   ["music", "song", "beat", "rhythm", "melody", "note", "concert"],
    "tech":    ["tech", "code", "computer", "data", "network", "digital", "cyber", "ai", "robot"],
    "weather": ["storm", "rain", "snow", "cloud", "lightning", "wind", "weather"],
}

_MUSIC_PROMPTS = {
    "ocean":   "calm ambient ocean waves with soft piano melody, peaceful and serene",
    "space":   "epic cinematic space music, orchestral strings and synthesizers, majestic",
    "fire":    "intense dramatic orchestral music with percussion and brass, powerful",
    "forest":  "peaceful nature ambient music, acoustic guitar, gentle and relaxing",
    "city":    "modern upbeat electronic music with urban energy, dynamic",
    "music":   "dynamic musical composition with varied instruments, engaging melody",
    "tech":    "futuristic electronic ambient music, digital soundscape, innovative",
    "weather": "dramatic orchestral music with dynamic tension, cinematic",
    "default": "cinematic background orchestral music, compelling and atmospheric",
}

_WAN_NEGATIVE_PROMPT = (
    "Bright tones, overexposed, static, blurred details, subtitles, watermark, "
    "worst quality, low quality, ugly, incomplete, deformed, distorted"
)


def _detect_theme(text: str) -> str:
    t = text.lower()
    for theme, keywords in _THEMES.items():
        if any(k in t for k in keywords):
            return theme
    return "default"


# ── GPU pipelines: load once, delete after use to free VRAM ───────────────────

def _load_musicgen(cache: str):
    import torch
    from transformers import MusicgenForConditionalGeneration, AutoProcessor
    print("[VideoAgent] Loading facebook/musicgen-medium...")
    processor = AutoProcessor.from_pretrained("facebook/musicgen-medium", cache_dir=cache)
    model = MusicgenForConditionalGeneration.from_pretrained(
        "facebook/musicgen-medium",
        torch_dtype=torch.float16,
        cache_dir=cache,
    ).to("cuda")
    return processor, model


def _load_wan(cache: str):
    import torch
    from diffusers import AutoencoderKLWan, WanPipeline
    from diffusers.schedulers.scheduling_unipc_multistep import UniPCMultistepScheduler
    print("[VideoAgent] Loading Wan-AI/Wan2.1-T2V-1.3B...")
    vae = AutoencoderKLWan.from_pretrained(
        "Wan-AI/Wan2.1-T2V-1.3B", subfolder="vae",
        torch_dtype=torch.float32, cache_dir=cache,
    )
    pipe = WanPipeline.from_pretrained(
        "Wan-AI/Wan2.1-T2V-1.3B",
        vae=vae,
        torch_dtype=torch.bfloat16,
        cache_dir=cache,
    )
    pipe.scheduler = UniPCMultistepScheduler.from_config(
        pipe.scheduler.config, flow_shift=8.0
    )
    pipe.enable_model_cpu_offload()
    return pipe


# ── Animated scene fallback (CPU) ─────────────────────────────────────────────

_PALETTES = {
    "ocean":   ([0, 10, 40],   [0, 80, 160],  [0, 160, 220]),
    "space":   ([0, 0, 15],    [20, 0, 60],   [180, 180, 255]),
    "fire":    ([20, 0, 0],    [180, 40, 0],  [255, 200, 50]),
    "forest":  ([0, 20, 0],    [0, 80, 20],   [100, 220, 80]),
    "city":    ([10, 10, 20],  [40, 40, 60],  [255, 220, 100]),
    "music":   ([10, 0, 30],   [80, 0, 120],  [220, 80, 255]),
    "tech":    ([0, 20, 10],   [0, 80, 40],   [0, 255, 120]),
    "weather": ([10, 10, 30],  [60, 60, 100], [200, 220, 255]),
    "default": ([10, 5, 20],   [40, 20, 80],  [180, 120, 255]),
}


class VideoAgent:
    def __init__(self, resolution: tuple = (832, 480), fps: int = 16):
        self.resolution = resolution  # (W, H) — matches Wan2.1 native output
        self.fps = fps

    # ── TTS audio ────────────────────────────────────────────────────────────

    def _generate_tts(self, text: str, path: str) -> str:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        try:
            from gtts import gTTS
            from pydub import AudioSegment
            mp3 = path.replace(".wav", "_gtts.mp3")
            gTTS(text=text, lang="en").save(mp3)
            AudioSegment.from_mp3(mp3).export(path, format="wav")
            os.remove(mp3)
            if os.path.isfile(path) and os.path.getsize(path) > 0:
                return path
        except Exception:
            pass
        try:
            import sys, pyttsx3
            if sys.platform == "win32":
                import pythoncom; pythoncom.CoInitialize()
            try:
                e = pyttsx3.init(); e.save_to_file(text, path); e.runAndWait()
            finally:
                if sys.platform == "win32":
                    import pythoncom as _pc; _pc.CoUninitialize()
            if os.path.isfile(path) and os.path.getsize(path) > 0:
                return path
        except Exception:
            pass
        raise RuntimeError("All TTS methods failed")

    # ── GPU path: MusicGen + Wan2.1 ──────────────────────────────────────────

    def _generate_music(self, prompt: str, duration_sec: float, path: str) -> str:
        import torch
        cache = os.getenv("HF_HOME", "/app/models/huggingface")
        theme = _detect_theme(prompt)
        music_prompt = _MUSIC_PROMPTS.get(theme, _MUSIC_PROMPTS["default"])
        print(f"[VideoAgent] Music prompt: {music_prompt}")

        processor, model = _load_musicgen(cache)
        # ~51.2 tokens/sec at 32kHz; cap at 1500 (~29s)
        max_tokens = min(int(duration_sec * 51.2), 1500)
        inputs = processor(text=[music_prompt], padding=True, return_tensors="pt").to("cuda")
        with torch.no_grad():
            audio_values = model.generate(**inputs, max_new_tokens=max_tokens)
        sample_rate = model.config.audio_encoder.sampling_rate  # 32000
        audio_np = audio_values[0, 0].cpu().float().numpy()
        wavfile.write(path, sample_rate, audio_np)
        del model, processor, audio_values
        torch.cuda.empty_cache()
        print(f"[VideoAgent] Music generated ({duration_sec:.1f}s target) → {path}")
        return path

    def _generate_wan_frames(self, prompt: str, num_frames: int = 81) -> list:
        import torch
        cache = os.getenv("HF_HOME", "/app/models/huggingface")
        pipe = _load_wan(cache)
        W, H = self.resolution
        result = pipe(
            prompt=prompt,
            negative_prompt=_WAN_NEGATIVE_PROMPT,
            height=H,
            width=W,
            num_frames=num_frames,
            guidance_scale=5.0,
            num_inference_steps=30,
        )
        frames = result.frames[0]  # list of PIL.Image
        del pipe
        import torch as _t; _t.cuda.empty_cache()
        print(f"[VideoAgent] Wan2.1 generated {len(frames)} frames at {W}x{H}")
        return frames

    def _mix_audio(self, music_path: str, tts_path: str, out_path: str, duration_sec: float) -> str:
        """Blend music (30% vol) under TTS narration, trimmed/looped to duration."""
        from pydub import AudioSegment
        target_ms = int(duration_sec * 1000)
        try:
            narration = AudioSegment.from_wav(tts_path)
            music = AudioSegment.from_wav(music_path)
            # Loop music if shorter than narration
            while len(music) < target_ms:
                music = music + music
            music = music[:target_ms] - 10  # trim + lower volume 10dB
            narration = narration[:target_ms]
            mixed = narration.overlay(music)
            mixed.export(out_path, format="wav")
            return out_path
        except Exception as e:
            print(f"[VideoAgent] Audio mix failed ({e}), using TTS only")
            return tts_path

    def _run_sync_gpu(self, topic: str, prompt: str, output_path: str) -> str:
        from agents.text_agent import TextAgent
        import torch

        narration = asyncio.run(TextAgent().run(topic, prompt))
        os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
        base = output_path.replace(".mp4", "")

        # Step 1: TTS narration
        tts_path = f"{base}_tts.wav"
        self._generate_tts(narration, tts_path)
        sr, raw = wavfile.read(tts_path)
        duration = len(raw) / sr

        # Step 2: Music (sequential — frees VRAM before video gen)
        music_path = f"{base}_music.wav"
        self._generate_music(prompt, duration, music_path)

        # Step 3: Mix audio
        mixed_path = f"{base}_mixed.wav"
        self._mix_audio(music_path, tts_path, mixed_path, duration)

        # Step 4: Wan2.1 video frames
        frames_pil = self._generate_wan_frames(prompt, num_frames=81)
        W, H = self.resolution
        frames_np = [np.array(f.resize((W, H))) for f in frames_pil]
        n = len(frames_np)

        # Step 5: Build subtitle lines from narration
        words = narration.split()
        chunk = max(1, len(words) * 3 // max(1, int(duration)))
        lines = [" ".join(words[i:i + chunk]) for i in range(0, len(words), chunk)] or [""]

        def make_frame(t: float) -> np.ndarray:
            idx = int(t * self.fps) % n
            frame = frames_np[idx].copy()
            if frame.ndim == 3 and frame.shape[2] == 4:
                frame = frame[:, :, :3]
            self._draw_subtitle(frame, lines, t, duration)
            return frame

        # Step 6: Encode
        audio_clip = AudioFileClip(mixed_path)
        video = VideoClip(make_frame, duration=duration).with_audio(audio_clip)
        video.write_videofile(output_path, fps=self.fps, logger=None)

        for tmp in (tts_path, music_path, mixed_path):
            try: os.remove(tmp)
            except Exception: pass

        print(f"[VideoAgent] GPU video done → {output_path}")
        return output_path

    # ── CPU fallback: animated numpy/cv2 scenes ───────────────────────────────

    def _draw_subtitle(self, frame: np.ndarray, lines: list, t: float, duration: float):
        try:
            import cv2
            H, W = frame.shape[:2]
            n = len(lines)
            if not n: return
            idx = min(int(t / duration * n), n - 1)
            text = lines[idx]
            font, scale, thick = cv2.FONT_HERSHEY_SIMPLEX, 0.8, 2
            (tw, _), _ = cv2.getTextSize(text, font, scale, thick)
            x, y = max(10, (W - tw) // 2), H - 40
            cv2.putText(frame, text, (x+2, y+2), font, scale, (0,0,0), thick+2, cv2.LINE_AA)
            cv2.putText(frame, text, (x, y),   font, scale, (255,255,255), thick, cv2.LINE_AA)
        except Exception:
            pass

    def _build_scene_fn(self, theme, duration, lines):
        W, H = self.resolution
        bg, mid, hi = [np.array(c, dtype=np.uint8) for c in _PALETTES.get(theme, _PALETTES["default"])]
        rng = np.random.default_rng(42)
        if theme == "ocean":   return self._scene_ocean(W, H, bg, mid, hi, duration, lines, rng)
        if theme == "space":   return self._scene_space(W, H, bg, mid, hi, duration, lines, rng)
        if theme == "fire":    return self._scene_fire(W, H, bg, mid, hi, duration, lines, rng)
        if theme == "tech":    return self._scene_tech(W, H, bg, mid, hi, duration, lines, rng)
        return self._scene_particles(W, H, bg, mid, hi, duration, lines, rng)

    def _scene_ocean(self, W, H, bg, mid, hi, dur, lines, rng):
        def f(t):
            frame = np.zeros((H,W,3), dtype=np.uint8)
            for y in range(H): frame[y] = (bg*(1-y/H)+mid*(y/H)).astype(np.uint8)
            x = np.arange(W)
            for amp,freq,spd,cm in [(30,.015,.8,.4),(20,.025,1.2,.6),(12,.04,1.8,.85)]:
                wy=(H*.55+amp*np.sin(freq*x+t*spd*np.pi*2)).astype(int).clip(0,H-1)
                col=(mid*(1-cm)+hi*cm).astype(np.uint8)
                for xi in range(W): frame[wy[xi]:min(wy[xi]+6,H),xi]=col
            self._draw_subtitle(frame,lines,t,dur); return frame
        return f

    def _scene_space(self, W, H, bg, mid, hi, dur, lines, rng):
        sx,sy,sb=rng.integers(0,W,300),rng.integers(0,H,300),rng.uniform(.3,1.,300)
        planets=[{"cx":W*.2,"cy":H*.35,"r":55,"col":[180,120,60],"or":0,"spd":0},
                 {"cx":W*.7,"cy":H*.4,"r":35,"col":[100,140,200],"or":140,"spd":.3},
                 {"cx":W*.7,"cy":H*.4,"r":15,"col":[200,80,80],"or":220,"spd":.5}]
        def f(t):
            frame=np.zeros((H,W,3),dtype=np.uint8)
            for y in range(H): frame[y]=(bg+mid*(y/H*.3)).astype(np.uint8).clip(0,255)
            for i in range(300):
                bv=np.clip(int(sb[i]*(1+.2*np.sin(t*2+i))*255),0,255)
                frame[sy[i],sx[i]]=[bv,bv,min(bv+30,255)]
            try:
                import cv2
                for p in planets:
                    a=t*p["spd"]*np.pi*2; cx=int(p["cx"]+p["or"]*np.cos(a)); cy=int(p["cy"]+p["or"]*np.sin(a))
                    if p["or"]>0: cv2.ellipse(frame,(int(p["cx"]),int(p["cy"])),(int(p["or"]),int(p["or"]*.35)),0,0,360,(40,40,60),1)
                    col=tuple(int(c) for c in p["col"]); cv2.circle(frame,(cx,cy),p["r"],col,-1)
            except Exception: pass
            self._draw_subtitle(frame,lines,t,dur); return frame
        return f

    def _scene_fire(self, W, H, bg, mid, hi, dur, lines, rng):
        def f(t):
            frame=np.zeros((H,W,3),dtype=np.uint8)
            for y in range(H): frame[y]=(bg+mid*max(0,(H-y)/H)).astype(np.uint8).clip(0,255)
            x=np.arange(W)
            for i,(amp,freq,spd,yb,th) in enumerate([(80,.012,1.5,.75,15),(55,.02,2.1,.65,10),(35,.035,3.,.55,6),(20,.055,4.,.45,4)]):
                ph=t*spd*np.pi*2+i
                wy=(H*yb+amp*np.sin(freq*x+ph)+amp*.4*np.sin(freq*2.3*x-ph*1.1)).astype(int).clip(0,H-1)
                col=(mid*(1-i/4)+hi*(i/4)).astype(np.uint8)
                for xi in range(0,W,2): frame[wy[xi]:min(wy[xi]+th,H),xi]=col
            self._draw_subtitle(frame,lines,t,dur); return frame
        return f

    def _scene_tech(self, W, H, bg, mid, hi, dur, lines, rng):
        sx=rng.integers(0,W,20); sp=rng.uniform(.3,1.2,20); sl=rng.integers(30,120,20)
        def f(t):
            frame=np.zeros((H,W,3),dtype=np.uint8)
            gc=(mid*.3).astype(np.uint8)
            for gx in range(0,W,60): frame[:,gx]=gc
            for gy in range(0,H,40): frame[gy]=gc
            for i in range(20):
                hy=int((t*sp[i]*H+i*47)%H); ty=max(0,hy-sl[i])
                for y in range(ty,hy):
                    fade=(y-ty)/max(1,hy-ty); col=(hi*fade*fade).astype(np.uint8)
                    if 0<=sx[i]<W: frame[y,sx[i]]=col
                if 0<=hy<H: frame[hy,sx[i]]=hi
            try:
                import cv2; pulse=.5+.5*np.sin(t*3)
                for gx in range(60,W,120):
                    for gy in range(40,H,80):
                        cv2.circle(frame,(gx,gy),int(3+4*pulse),tuple(int(c) for c in (hi*pulse).astype(np.uint8)),-1)
            except Exception: pass
            self._draw_subtitle(frame,lines,t,dur); return frame
        return f

    def _scene_particles(self, W, H, bg, mid, hi, dur, lines, rng):
        n=120; px=rng.uniform(0,W,n); py=rng.uniform(0,H,n)
        vx=rng.uniform(-.5,.5,n)*W*.04; vy=rng.uniform(-.8,-.2,n)*H*.03
        sz=rng.integers(2,8,n)
        def f(t):
            frame=np.zeros((H,W,3),dtype=np.uint8)
            for y in range(H): frame[y]=(bg+mid*(y/H*.5)).astype(np.uint8).clip(0,255)
            try:
                import cv2
                for i in range(n):
                    xi,yi=int((px[i]+vx[i]*t*30)%W),int((py[i]+vy[i]*t*30)%H)
                    col=(hi*(.5+.5*np.sin(t*2+i))).astype(np.uint8)
                    cv2.circle(frame,(xi,yi),sz[i],tuple(int(c) for c in col),-1)
            except Exception:
                for i in range(n):
                    xi,yi=int((px[i]+vx[i]*t*30)%W),int((py[i]+vy[i]*t*30)%H)
                    frame[np.clip(yi,0,H-1),np.clip(xi,0,W-1)]=hi
            self._draw_subtitle(frame,lines,t,dur); return frame
        return f

    def _run_sync_cpu(self, topic: str, prompt: str, output_path: str) -> str:
        from agents.text_agent import TextAgent
        narration = asyncio.run(TextAgent().run(topic, prompt))
        os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
        tmp = output_path.replace(".mp4", "_tmp.wav")
        self._generate_tts(narration, tmp)
        sr, raw = wavfile.read(tmp)
        duration = len(raw) / sr
        theme = _detect_theme(f"{prompt} {narration}")
        words = narration.split()
        chunk = max(1, len(words)*3//max(1,int(duration)))
        lines = [" ".join(words[i:i+chunk]) for i in range(0,len(words),chunk)] or [""]
        make_frame = self._build_scene_fn(theme, duration, lines)
        audio_clip = AudioFileClip(tmp)
        video = VideoClip(make_frame, duration=duration).with_audio(audio_clip)
        video.write_videofile(output_path, fps=self.fps, logger=None)
        os.remove(tmp)
        print(f"[VideoAgent] CPU scene theme={theme} → {output_path}")
        return output_path

    # ── Entry point ────────────────────────────────────────────────────────────

    def _run_sync(self, topic: str, prompt: str, output_path: str) -> str:
        if _gpu_available():
            try:
                return self._run_sync_gpu(topic, prompt, output_path)
            except Exception as e:
                print(f"[VideoAgent] GPU path failed ({e}), falling back to CPU")
        return self._run_sync_cpu(topic, prompt, output_path)

    async def run(self, topic: str, prompt: str, output_path: str = "output.mp4") -> str:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, self._run_sync, topic, prompt, output_path)
