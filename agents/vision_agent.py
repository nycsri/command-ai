import asyncio
import functools
import cv2
import pytesseract
from PIL import Image
from transformers import AutoTokenizer, AutoModelForCausalLM


class VisionAgent:
    def __init__(self):
        import sys
        if sys.platform == "win32":
            pytesseract.pytesseract.tesseract_cmd = r'C:\Program Files\Tesseract-OCR\tesseract.exe'

        self.tokenizer = None
        self.model = None

        try:
            # Use Moondream2 for better local vision understanding
            model_id = "vikhyatk/moondream2"
            self.tokenizer = AutoTokenizer.from_pretrained(
                model_id, 
                trust_remote_code=True, 
                revision="2024-05-20"
            )
            self.model = AutoModelForCausalLM.from_pretrained(
                model_id,
                trust_remote_code=True,
                revision="2024-05-20",
                device_map="auto"
            )
        except Exception as e:
            print(f"Warning: Could not load Moondream2 model: {e}")
            print("Falling back to BLIP...")
            try:
                from transformers import BlipProcessor, BlipForConditionalGeneration
                self.processor = BlipProcessor.from_pretrained("Salesforce/blip-image-captioning-base")
                self.blip_model = BlipForConditionalGeneration.from_pretrained("Salesforce/blip-image-captioning-base")
            except Exception as e2:
                print(f"Warning: Could not load BLIP model: {e2}")

    def extract_text_from_image(self, image_path: str) -> str:
        try:
            image = cv2.imread(image_path)
            if image is None:
                raise ValueError(f"Could not load image: {image_path}")
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            _, threshold = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            return pytesseract.image_to_string(threshold).strip()
        except Exception as e:
            return f"Error extracting text: {str(e)}"

    def describe_image(self, image_path: str) -> str:
        if self.model is None or self.tokenizer is None:
            return "Vision model not loaded"
        
        try:
            image = Image.open(image_path).convert("RGB")
            # Moondream2 encoding
            image_embeds = self.model.encode_image(image)
            prompt = "Describe this image in detail."
            response = self.model.generate(
                image_embeds=image_embeds,
                tokenizer=self.tokenizer,
                prompt=prompt,
                max_length=256
            )
            return response
        except Exception as e:
            return f"Error describing image: {str(e)}"

    def preprocess_image(self, image_path: str, output_path: str = None,
                         resize: tuple = None, grayscale: bool = False) -> str:
        try:
            image = cv2.imread(image_path)
            if image is None:
                raise ValueError(f"Could not load image: {image_path}")
            processed = image.copy()
            if resize:
                processed = cv2.resize(processed, resize)
            if grayscale and len(processed.shape) > 2:
                processed = cv2.cvtColor(processed, cv2.COLOR_BGR2GRAY)
            if output_path is None:
                output_path = image_path.replace('.', '_processed.')
            cv2.imwrite(output_path, processed)
            return output_path
        except Exception as e:
            return f"Error preprocessing image: {str(e)}"

    def detect_edges(self, image_path: str, output_path: str = None) -> str:
        try:
            image = cv2.imread(image_path)
            if image is None:
                raise ValueError(f"Could not load image: {image_path}")
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            blurred = cv2.GaussianBlur(gray, (5, 5), 0)
            edges = cv2.Canny(blurred, 50, 150)
            if output_path is None:
                output_path = image_path.replace('.', '_edges.')
            cv2.imwrite(output_path, edges)
            return output_path
        except Exception as e:
            return f"Error detecting edges: {str(e)}"

    def get_image_info(self, image_path: str) -> dict:
        try:
            image = cv2.imread(image_path)
            if image is None:
                return {"error": f"Could not load image: {image_path}"}
            height, width = image.shape[:2]
            channels = image.shape[2] if len(image.shape) > 2 else 1
            return {
                "path": image_path,
                "width": width,
                "height": height,
                "channels": channels,
                "size_bytes": image.nbytes,
                "dtype": str(image.dtype),
            }
        except Exception as e:
            return {"error": str(e)}

    def _run_sync(self, task: str, image_path: str, **kwargs) -> str:
        task = task.lower()
        if task in ("ocr", "extract_text"):
            return self.extract_text_from_image(image_path)
        elif task in ("describe", "caption"):
            return self.describe_image(image_path)
        elif task == "preprocess":
            return self.preprocess_image(image_path, **kwargs)
        elif task == "edges":
            return self.detect_edges(image_path, **kwargs)
        elif task == "info":
            return str(self.get_image_info(image_path))
        return f"Unknown vision task: {task}. Available: ocr, describe, preprocess, edges, info"

    async def run(self, task: str, image_path: str, **kwargs) -> str:
        loop = asyncio.get_running_loop()
        fn = functools.partial(self._run_sync, task, image_path, **kwargs)
        return await loop.run_in_executor(None, fn)
