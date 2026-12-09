import os
from PIL import Image, ImageEnhance, ImageOps

def create_pixel_art(
    input_path: str,
    output_path: str,
    grid_width: int = 72,
    scale_factor: int = 15,
    colors: int = 48,
    add_grid: bool = True
):
    """
    Transforms a real photograph into a rich, authentic retro pixel-art painting
    using pure algorithmic downsampling, palette quantization, and nearest-neighbor upscaling.
    No generative AI hallucinations—100% deterministic pixel-art transformation.
    """
    img = Image.open(input_path).convert("RGB")
    orig_w, orig_h = img.size
    aspect = orig_h / orig_w
    grid_height = int(grid_width * aspect)

    # 1. Subtle saturation and contrast pop for retro arcade aesthetic
    enhancer_col = ImageEnhance.Color(img)
    img = enhancer_col.enhance(1.25)
    enhancer_con = ImageEnhance.Contrast(img)
    img = enhancer_con.enhance(1.18)

    # 2. Downsample to pixel grid resolution using BICUBIC for clean feature preservation
    small = img.resize((grid_width, grid_height), Image.Resampling.BICUBIC)

    # 3. Quantize palette to fixed number of distinct retro colors with Floyd-Steinberg dithering
    quantized = small.quantize(colors=colors, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.FLOYDSTEINBERG).convert("RGB")

    # 4. Upscale with crisp NEAREST neighbor interpolation (no blurring, pure sharp pixels)
    target_w = grid_width * scale_factor
    target_h = grid_height * scale_factor
    pixel_art = quantized.resize((target_w, target_h), Image.Resampling.NEAREST)

    # 5. Optional subtle retro pixel-grid overlay for authentic digital canvas feel
    if add_grid and scale_factor >= 8:
        grid_overlay = Image.new("RGBA", (target_w, target_h), (0, 0, 0, 0))
        from PIL import ImageDraw
        draw = ImageDraw.Draw(grid_overlay)
        
        # Draw very subtle semi-transparent grid lines
        grid_color = (0, 0, 0, 28)
        for x in range(0, target_w, scale_factor):
            draw.line([(x, 0), (x, target_h)], fill=grid_color, width=1)
        for y in range(0, target_h, scale_factor):
            draw.line([(y, 0), (target_w, y)], fill=grid_color, width=1)
        
        pixel_art = pixel_art.convert("RGBA")
        pixel_art = Image.alpha_composite(pixel_art, grid_overlay).convert("RGB")

    pixel_art.save(output_path, "PNG", quality=100)
    print(f"✅ Generated Pixel Art Painting at {output_path} ({target_w}x{target_h}, {grid_width}x{grid_height} grid)")

if __name__ == "__main__":
    src = "/Users/USER/.gemini/antigravity/brain/11c629ec-fd61-41aa-b780-4b750a487d33/.user_uploaded/media_1788635610264.jpg"
    dst = "/Users/USER/Projects/antigravity-os/examples/pixel_art_canvas.png"
    create_pixel_art(src, dst, grid_width=80, scale_factor=14, colors=48, add_grid=True)
