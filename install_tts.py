#!/usr/bin/env python3
"""
TTS Installation Helper for Command-AI

Coqui TTS is not compatible with Python 3.13 yet.
This script helps install TTS in a separate Python 3.11/3.12 environment.
"""

import sys
import subprocess
import os
import platform

def check_python_version():
    """Check if current Python version supports TTS"""
    version = sys.version_info
    if version.major == 3 and version.minor >= 11 and version.minor <= 12:
        return True
    return False

def create_tts_environment():
    """Create a separate environment for TTS"""
    print("Creating TTS-compatible Python environment...")

    env_name = "command-ai-tts"
    python_cmd = "python3.11" if platform.system() == "Windows" else "python3.11"

    try:
        # Try Python 3.11 first
        subprocess.run([python_cmd, "--version"], check=True, capture_output=True)
        print(f"✓ Found {python_cmd}")
    except (subprocess.CalledProcessError, FileNotFoundError):
        try:
            # Try Python 3.12
            python_cmd = "python3.12" if platform.system() == "Windows" else "python3.12"
            subprocess.run([python_cmd, "--version"], check=True, capture_output=True)
            print(f"✓ Found {python_cmd}")
        except (subprocess.CalledProcessError, FileNotFoundError):
            print("✗ No compatible Python version found (3.11 or 3.12 required)")
            print("\nPlease install Python 3.11 or 3.12:")
            print("  Windows: https://www.python.org/downloads/")
            print("  Linux/macOS: Use your package manager or pyenv")
            return False

    # Create virtual environment
    try:
        subprocess.run([python_cmd, "-m", "venv", env_name], check=True)
        print(f"✓ Created virtual environment: {env_name}")
    except subprocess.CalledProcessError as e:
        print(f"✗ Failed to create virtual environment: {e}")
        return False

    # Install requirements
    pip_cmd = os.path.join(env_name, "Scripts", "pip.exe") if platform.system() == "Windows" else os.path.join(env_name, "bin", "pip")

    try:
        print("Installing TTS and dependencies...")
        subprocess.run([pip_cmd, "install", "--upgrade", "pip"], check=True)

        # Install TTS
        subprocess.run([pip_cmd, "install", "TTS"], check=True)
        print("✓ TTS installed successfully")

        # Install other audio dependencies
        subprocess.run([pip_cmd, "install", "pydub", "scipy"], check=True)
        print("✓ Audio dependencies installed")

    except subprocess.CalledProcessError as e:
        print(f"✗ Failed to install packages: {e}")
        return False

    return True

def create_tts_wrapper():
    """Create a wrapper script to use TTS from the separate environment"""
    wrapper_content = '''#!/usr/bin/env python3
"""
TTS Wrapper for Command-AI
Uses TTS from separate Python environment
"""

import sys
import os
import subprocess
import json

def generate_audio(text: str, output_path: str = "output.wav") -> str:
    """Generate audio using TTS from separate environment"""

    # Path to TTS environment
    tts_env = os.path.join(os.path.dirname(__file__), "command-ai-tts")

    if not os.path.exists(tts_env):
        raise RuntimeError("TTS environment not found. Run: python install_tts.py")

    # TTS script to run in the environment
    tts_script = f"""
import sys
sys.path.insert(0, r"{os.path.dirname(__file__)}")

try:
    from TTS.api import TTS
    import os

    # Initialize TTS
    tts = TTS(model_name="tts_models/multilingual/multi-dataset/xtts_v2", gpu=True)

    # Generate audio
    output_dir = os.path.dirname(r"{output_path}") or "."
    os.makedirs(output_dir, exist_ok=True)

    tts.tts_to_file(text=r"{text}", file_path=r"{output_path}", language="en")
    print("SUCCESS")

except Exception as e:
    print(f"ERROR: {{e}}")
"""

    # Run TTS in the separate environment
    if platform.system() == "Windows":
        python_exe = os.path.join(tts_env, "Scripts", "python.exe")
    else:
        python_exe = os.path.join(tts_env, "bin", "python")

    try:
        result = subprocess.run(
            [python_exe, "-c", tts_script],
            capture_output=True,
            text=True,
            timeout=60
        )

        if result.returncode == 0 and "SUCCESS" in result.stdout:
            return output_path
        else:
            raise RuntimeError(f"TTS failed: {result.stderr}")

    except subprocess.TimeoutExpired:
        raise RuntimeError("TTS generation timed out")
    except FileNotFoundError:
        raise RuntimeError(f"TTS environment not found at {tts_env}")

if __name__ == "__main__":
    import platform

    if len(sys.argv) < 2:
        print("Usage: python tts_wrapper.py 'text to speak' [output.wav]")
        sys.exit(1)

    text = sys.argv[1]
    output_path = sys.argv[2] if len(sys.argv) > 2 else "output.wav"

    try:
        result = generate_audio(text, output_path)
        print(f"Audio saved to: {result}")
    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)
'''

    with open("tts_wrapper.py", "w") as f:
        f.write(wrapper_content)

    print("✓ Created tts_wrapper.py")

def main():
    print("Command-AI TTS Installation Helper")
    print("=" * 40)

    if check_python_version():
        print("✓ Current Python version supports TTS")
        print("Installing TTS in current environment...")
        try:
            subprocess.run([sys.executable, "-m", "pip", "install", "TTS"], check=True)
            print("✓ TTS installed successfully!")
            return
        except subprocess.CalledProcessError:
            print("✗ Failed to install TTS in current environment")
            print("Falling back to separate environment setup...")

    print("\nSetting up separate TTS environment...")

    if create_tts_environment():
        create_tts_wrapper()
        print("\n" + "=" * 40)
        print("TTS Setup Complete!")
        print("=" * 40)
        print("✓ Separate Python environment created: command-ai-tts/")
        print("✓ TTS installed in separate environment")
        print("✓ Wrapper script created: tts_wrapper.py")
        print("\nTo use TTS:")
        print("  python tts_wrapper.py 'Hello world' output.wav")
        print("\nThe AudioAgent will automatically detect and use TTS when available.")
    else:
        print("\n" + "=" * 40)
        print("TTS Setup Failed")
        print("=" * 40)
        print("The AudioAgent will use pyttsx3 fallback (offline TTS).")
        print("To enable full TTS later:")
        print("1. Install Python 3.11 or 3.12")
        print("2. Run: python install_tts.py")

if __name__ == "__main__":
    main()