import asyncio
import os
import pyttsx3


class AudioAgent:
    def __init__(self):
        self.tts = None
        self.engine = None

        # Try Coqui TTS first (if available)
        try:
            from TTS.api import TTS
            # Use Coqui XTTS-v2 for high-quality local TTS
            self.tts = TTS(model_name="tts_models/multilingual/multi-dataset/xtts_v2", gpu=True)
            print("✓ Coqui TTS XTTS-v2 loaded successfully")
        except ImportError:
            print("⚠ Coqui TTS not available (Python 3.13 compatibility issue)")
            print("   Falling back to pyttsx3 (offline TTS)")
        except Exception as e:
            print(f"Warning: Could not load XTTS-v2: {e}")
            print("Falling back to glow-tts...")
            try:
                from TTS.api import TTS
                self.tts = TTS(model_name="tts_models/en/ljspeech/glow-tts", gpu=True)
                print("✓ Coqui TTS glow-tts loaded successfully")
            except Exception as e2:
                print(f"Warning: Could not load glow-tts: {e2}")
                print("   Falling back to pyttsx3 (offline TTS)")

        # Initialize pyttsx3 as fallback
        if self.tts is None:
            try:
                self.engine = pyttsx3.init()
                print("✓ pyttsx3 TTS engine initialized")
            except Exception as e:
                print(f"✗ Could not initialize pyttsx3: {e}")

    def _save_sync(self, text: str, output_path: str) -> str:
        if self.tts is not None:
            # Use Coqui TTS (in main environment)
            # Ensure output directory exists
            os.makedirs(os.path.dirname(output_path) or '.', exist_ok=True)
            self.tts.tts_to_file(text=text, file_path=output_path, language="en")
            return output_path
        else:
            # Try TTS wrapper (separate environment)
            try:
                import subprocess
                import sys

                wrapper_path = os.path.join(os.path.dirname(__file__), "..", "tts_wrapper.py")
                if os.path.exists(wrapper_path):
                    result = subprocess.run([
                        sys.executable, wrapper_path, text, output_path
                    ], capture_output=True, text=True, timeout=60)

                    if result.returncode == 0:
                        return output_path
                    else:
                        print(f"TTS wrapper failed: {result.stderr}")
            except Exception as e:
                print(f"TTS wrapper error: {e}")

            # Try gTTS (requires internet)
            try:
                from gtts import gTTS
                os.makedirs(os.path.dirname(output_path) or '.', exist_ok=True)
                gTTS(text=text, lang="en").save(output_path)
                return output_path
            except Exception as gtts_err:
                print(f"gTTS failed: {gtts_err}")

            # Final fallback to pyttsx3
            if self.engine is not None:
                os.makedirs(os.path.dirname(output_path) or '.', exist_ok=True)
                self.engine.save_to_file(text, output_path)
                self.engine.runAndWait()
                return output_path
            else:
                raise RuntimeError("No TTS engine available (tried Coqui, gTTS, pyttsx3).")

    async def save(self, text: str, output_path: str = "output.wav") -> str:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, self._save_sync, text, output_path)

    async def run(self, topic: str, prompt: str, output_path: str = "output.wav") -> str:
        from agents.text_agent import TextAgent
        response = await TextAgent().run(topic, prompt)
        audio_path = await self.save(response, output_path)
        return audio_path
