"""
fal.ai Nano Banana 2 API ラッパー。
レシピ1件につき最大3枚（完成/プロセス/俯瞰）を生成する。
"""

import os
from dataclasses import dataclass

import fal_client

from config.settings import FAL_KEY

# fal_client は FAL_KEY 環境変数を参照するため事前にセット
os.environ.setdefault("FAL_KEY", FAL_KEY)

MODEL_ID = "fal-ai/nano-banana-2"


@dataclass
class GeneratedImage:
    url: str
    shot_type: str   # completed / process / overhead
    width: int
    height: int


def generate_image(prompt: str, negative_prompt: str = "", shot_type: str = "completed") -> GeneratedImage | None:
    """fal.ai Nano Banana 2 で画像を1枚生成する。"""
    try:
        result = fal_client.run(
            MODEL_ID,
            arguments={
                "prompt": prompt,
                "negative_prompt": negative_prompt or "blurry, ugly, bad food, unappetizing, artificial, cartoon",
                "image_size": "landscape_4_3",
                "num_inference_steps": 28,
                "guidance_scale": 3.5,
                "num_images": 1,
                "enable_safety_checker": True,
            },
        )
        images = result.get("images", [])
        if not images:
            return None

        img = images[0]
        return GeneratedImage(
            url=img["url"],
            shot_type=shot_type,
            width=img.get("width", 0),
            height=img.get("height", 0),
        )
    except Exception as e:
        print(f"[fal.ai] 画像生成失敗 ({shot_type}): {e}")
        return None


def generate_recipe_images(
    completed_prompt: str,
    process_prompt: str = "",
    overhead_prompt: str = "",
) -> list[GeneratedImage]:
    """
    レシピ用画像セットを生成する（最大3枚）。
    完成ショットは必須、他2枚はプロンプトがある場合のみ生成。
    """
    images: list[GeneratedImage] = []

    # 1枚目: 完成ショット（必須）
    img = generate_image(completed_prompt, shot_type="completed")
    if img:
        images.append(img)

    # 2枚目: 調理プロセスショット（任意）
    if process_prompt:
        img = generate_image(process_prompt, shot_type="process")
        if img:
            images.append(img)

    # 3枚目: 俯瞰ショット（任意）
    if overhead_prompt:
        img = generate_image(overhead_prompt, shot_type="overhead")
        if img:
            images.append(img)

    return images
