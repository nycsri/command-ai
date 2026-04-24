#!/usr/bin/env python3
"""
Vision Agent Test Script
Demonstrates the vision capabilities of the agentic workflow
"""

from agents import VisionAgent
import os

def test_vision_agent():
    """Test the VisionAgent with sample operations"""

    vision = VisionAgent()

    # Test image info (doesn't require actual image file)
    print("Testing VisionAgent capabilities...")

    # Create a simple test image for demonstration
    import cv2
    import numpy as np

    # Create a simple test image
    test_image = np.zeros((100, 200, 3), dtype=np.uint8)
    test_image[:, :] = [255, 0, 0]  # Blue image
    cv2.putText(test_image, "TEST", (50, 50), cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
    cv2.imwrite("test_image.jpg", test_image)

    print("Created test image: test_image.jpg")

    # Test image info
    info = vision.run("info", "test_image.jpg")
    print(f"Image Info: {info}")

    # Test preprocessing
    processed = vision.run("preprocess", "test_image.jpg", resize=(50, 50))
    print(f"Preprocessed image: {processed}")

    # Test edge detection
    edges = vision.run("edges", "test_image.jpg")
    print(f"Edge detection result: {edges}")

    # Note: OCR and description require actual content and may not work with simple test image
    print("\nNote: OCR and image description work better with real images containing text/content")
    print("VisionAgent is ready for use!")

    # Clean up
    for file in ["test_image.jpg", "test_image_processed.jpg", "test_image_edges.jpg"]:
        if os.path.exists(file):
            os.remove(file)

if __name__ == "__main__":
    test_vision_agent()