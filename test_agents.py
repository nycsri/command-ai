import asyncio
import os
import sys

PASS = "PASS"
FAIL = "FAIL"

results = []

def check(name, coro):
    try:
        asyncio.run(coro())
        print(f"  [{PASS}] {name}")
        results.append((name, True))
    except Exception as e:
        print(f"  [{FAIL}] {name}: {e}")
        results.append((name, False))


# -- TextAgent ----------------------------------------------------------------
print("\nTextAgent")

async def test_text_route_math():
    from agents.text_agent import TextAgent
    assert TextAgent().route("math") == "llama3.1:8b"

async def test_text_route_code():
    from agents.text_agent import TextAgent
    assert TextAgent().route("coding") == "codellama"

async def test_text_run():
    from agents.text_agent import TextAgent
    response = await TextAgent().run("math", "Reply with just the number: 2 plus 2")
    assert isinstance(response, str) and len(response) > 0

check("route math -> llama3.1:8b", test_text_route_math)
check("route coding -> codellama", test_text_route_code)
check("run() returns LLM text", test_text_run)


# -- AudioAgent ---------------------------------------------------------------
print("\nAudioAgent")

async def test_audio_self_sufficient():
    from agents.audio_agent import AudioAgent
    path = await AudioAgent().run("math", "What is 2 plus 2?", output_path="test_audio.wav")
    assert os.path.exists(path), "wav not created"
    os.remove(path)

check("run(topic, prompt) -> wav without external input", test_audio_self_sufficient)


# -- VideoAgent ---------------------------------------------------------------
print("\nVideoAgent")

async def test_video_self_sufficient():
    from agents.video_agent import VideoAgent
    path = await VideoAgent().run("math", "What is 2 plus 2?", output_path="test_video.mp4")
    assert os.path.exists(path), "mp4 not created"
    os.remove(path)

check("run(topic, prompt) -> mp4 without external input", test_video_self_sufficient)


# -- VisionAgent --------------------------------------------------------------
print("\nVisionAgent")

async def test_vision_info():
    from agents.vision_agent import VisionAgent
    from PIL import Image
    img = Image.new("RGB", (100, 100), color=(255, 0, 0))
    img.save("test_image.png")
    result = await VisionAgent().run("info", "test_image.png")
    os.remove("test_image.png")
    assert "width" in result

check("run('info') returns image metadata", test_vision_info)


# -- Summary ------------------------------------------------------------------
passed = sum(1 for _, ok in results if ok)
total = len(results)
print(f"\n{'-'*40}")
print(f"Results: {passed}/{total} passed")
if passed < total:
    sys.exit(1)
