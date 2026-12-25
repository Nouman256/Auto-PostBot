import io
import json
import os
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

try:
    from google import genai
    from google.genai import types
except Exception:
    genai = None
    types = None

SIZE = 1080
OUT = Path('generated_images'); OUT.mkdir(exist_ok=True)
IMAGE_MODEL = os.getenv('GEMINI_IMAGE_MODEL', 'gemini-3.1-flash-image').strip()
API_KEY = os.getenv('GEMINI_API_KEY', '').strip()
FONT_DIRS = [Path('/usr/share/fonts/truetype/dejavu'), Path('/usr/share/fonts/truetype/liberation2')]
FONT_DIR = next((p for p in FONT_DIRS if p.exists()), FONT_DIRS[0])
PALETTE = {'technical': ('#67D7FF', '#132239', 'TECHVISION / TECH INSIGHTS'), 'engagement': ('#FFC66D', '#24203A', 'TECHVISION / COMMUNITY')}
QUEUE_DIR = Path('images/queue')
USED_FILE = Path('images/used.json')
QUEUE_EXTENSIONS = {'.png', '.jpg', '.jpeg', '.webp'}

def font(size, bold=False):
    names = ['DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf', 'LiberationSans-Bold.ttf' if bold else 'LiberationSans-Regular.ttf']
    for directory in FONT_DIRS:
        for name in names:
            path = directory / name
            if path.exists(): return ImageFont.truetype(str(path), size)
    return ImageFont.load_default()

def wrap(draw, text, width, size, bold=False):
    f = font(size, bold); lines = []; current = ''
    for word in text.split():
        candidate = (current + ' ' + word).strip()
        if draw.textbbox((0, 0), candidate, font=f)[2] <= width: current = candidate
        else:
            if current: lines.append(current)
            current = word
    if current: lines.append(current)
    return lines

def make(post, platform, index):
    category = post['category']; accent, panel, brand = PALETTE[category]
    is_li = platform == 'linkedin'
    headline = post['image_headline' if is_li else 'facebook_image_headline'].strip()
    sub = post['image_subheading' if is_li else 'facebook_image_subheading'].strip()
    bg = '#081321' if category == 'technical' else '#171529'
    im = Image.new('RGB', (SIZE, SIZE), bg); d = ImageDraw.Draw(im)
    d.rounded_rectangle((38, 38, 1042, 1042), radius=42, fill=panel, outline=accent, width=3)
    d.rounded_rectangle((82, 84, 998, 92), radius=4, fill=accent)
    d.text((82, 125), brand, font=font(21, True), fill='#D9E5F0')
    label = 'PRACTICAL INSIGHT' if category == 'technical' else 'YOUR TAKE?'
    d.rounded_rectangle((82, 180, 390, 234), radius=20, fill='#213650', outline=accent, width=2)
    d.text((101, 195), label, font=font(19, True), fill=accent)
    if category == 'technical':
        d.rounded_rectangle((800, 170, 968, 308), radius=18, fill='#0A1727', outline='#38536C', width=2)
        for i, c in enumerate(('#FF7B72', '#FFC66D', '#67D7FF')): d.ellipse((820 + i * 27, 190, 836 + i * 27, 206), fill=c)
        for j, w in enumerate((115, 92, 128, 72)): d.rounded_rectangle((820, 228 + j * 18, 820 + w, 235 + j * 18), radius=3, fill=accent if j == 0 else '#536D85')
    else:
        d.rounded_rectangle((810, 176, 962, 290), radius=28, fill='#302B4B', outline=accent, width=3)
        d.polygon([(838, 284), (860, 284), (841, 307)], fill=accent)
        d.text((850, 194), '?', font=font(70, True), fill=accent)
    size = 70; lines = wrap(d, headline.upper(), 830, size, True)
    while len(lines) > 4 and size > 42: size -= 4; lines = wrap(d, headline.upper(), 830, size, True)
    if len(lines) > 4: size = 42; lines = wrap(d, headline.upper(), 830, size, True)
    y = 355
    for line in lines: d.text((82, y), line, font=font(size, True), fill='#FFFFFF'); y += size + 18
    top = max(700, min(790, y + 24))
    d.rounded_rectangle((82, top, 998, top + 150), radius=26, fill='#0B1728', outline='#3C526A', width=2)
    d.rounded_rectangle((108, top + 25, 117, top + 125), radius=4, fill=accent)
    ss = 27; sl = wrap(d, sub, 790, ss)
    while len(sl) > 3 and ss > 20: ss -= 2; sl = wrap(d, sub, 790, ss)
    sy = top + 36
    for line in sl[:3]: d.text((145, sy), line, font=font(ss), fill='#D9E4F0'); sy += ss + 9
    d.line((82, 965, 998, 965), fill='#3C526A', width=2)
    d.text((82, 982), 'WEB DEVELOPMENT  /  SEO  /  DIGITAL BUSINESS', font=font(17, True), fill='#A7B9CB')
    safe = ''.join(c if c.isalnum() else '_' for c in post['title'].lower())[:30].strip('_')
    path = OUT / f"{post['run_date']}_{post['slot']}_{index}_{platform}_{safe}.png"; im.save(path, optimize=True); return str(path)

def used_queue_names():
    try:
        data = json.loads(USED_FILE.read_text(encoding='utf-8')) if USED_FILE.exists() else []
    except (ValueError, OSError):
        data = []
    names = set()
    if isinstance(data, list):
        for item in data:
            if isinstance(item, dict) and item.get('file'):
                names.add(item['file'])
            elif isinstance(item, str):
                names.add(item)
    return names

def pick_queue_image(post):
    """Next unused manually-made image from images/queue, preferring the post category."""
    if not QUEUE_DIR.is_dir():
        return None, 0
    used = used_queue_names()
    files = sorted(f for f in QUEUE_DIR.iterdir() if f.is_file() and f.suffix.lower() in QUEUE_EXTENSIONS and f.name not in used)
    if not files:
        return None, 0
    category = post.get('category', '')
    preferred = [f for f in files if f.name.lower().startswith(category + '_')]
    return (preferred[0] if preferred else files[0]), len(files)

def queue_image(post, platform, index, source):
    """Overlay headline, subheading and branding on a manually-made queue image."""
    is_li = platform == 'linkedin'
    headline = post['image_headline' if is_li else 'facebook_image_headline'].strip()
    sub = post['image_subheading' if is_li else 'facebook_image_subheading'].strip()
    accent = PALETTE[post['category']][0]
    im = Image.open(source).convert('RGB')
    side = min(im.width, im.height)
    left = (im.width - side) // 2; top = (im.height - side) // 2
    im = im.crop((left, top, left + side, top + side)).resize((SIZE, SIZE))
    # Dark gradient over the lower half so overlay text stays readable on any scene.
    overlay = Image.new('L', (1, SIZE), 0)
    for y in range(SIZE):
        overlay.putpixel((0, y), 0 if y < 520 else min(225, int((y - 520) / 560 * 225)))
    shade = Image.new('RGB', (SIZE, SIZE), (4, 10, 22))
    im = Image.composite(shade, im, overlay.resize((SIZE, SIZE)))
    d = ImageDraw.Draw(im)
    # Brand pill, top-left
    brand = 'TechVision Digital'
    bf = font(30, True)
    bw = d.textbbox((0, 0), brand, font=bf)[2]
    d.rounded_rectangle((56, 52, 56 + bw + 84, 52 + 62), radius=31, fill=(6, 18, 34), outline=accent, width=2)
    d.ellipse((82, 74, 100, 92), fill=accent)
    d.text((114, 66), brand, font=bf, fill='#FFFFFF')
    # Headline + subheading, bottom-left
    size = 66; lines = wrap(d, headline, 950, size, True)
    while len(lines) > 3 and size > 40:
        size -= 4; lines = wrap(d, headline, 950, size, True)
    sub_lines = wrap(d, sub, 940, 30)[:2]
    block_h = len(lines) * (size + 14) + 18 + len(sub_lines) * 40
    y = SIZE - 64 - block_h
    d.rounded_rectangle((56, y + 6, 66, y + block_h - 6), radius=5, fill=accent)
    for line in lines:
        d.text((92, y), line, font=font(size, True), fill='#FFFFFF'); y += size + 14
    y += 10
    for line in sub_lines:
        d.text((92, y), line, font=font(30), fill='#D9E4F0'); y += 40
    safe = ''.join(c if c.isalnum() else '_' for c in post['title'].lower())[:30].strip('_')
    path = OUT / f"{post['run_date']}_{post['slot']}_{index}_{platform}_{safe}.png"
    im.save(path, optimize=True)
    print(f'Manual queue image used for {platform}: {source.name} -> {path}')
    return str(path)

def ai_image(post, platform, index):
    is_li = platform == 'linkedin'
    headline = post['image_headline' if is_li else 'facebook_image_headline'].strip()
    sub = post['image_subheading' if is_li else 'facebook_image_subheading'].strip()
    scene = post.get('image_scene', '')
    prompt = (
        'Create a professional square social media poster for TechVision Digital. '
        'Deep navy background, glowing orange and cyan accents, premium modern 3D depth, clean corporate lighting. '
        'Original design, not copied from any brand. '
        f"Visual scene based on this post topic: {post.get('title', '')}. Scene: {scene} "
        f'Large bold white headline text spelled EXACTLY as: "{headline}". '
        f'Smaller subheading text spelled EXACTLY as: "{sub}". '
        'Bottom brand line text exactly: "TechVision Digital". '
        'No other text, no other company logos, no watermark, and no people unless the scene truly needs them.'
    )
    client = genai.Client(api_key=API_KEY)
    response = client.models.generate_content(
        model=IMAGE_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_modalities=['IMAGE'],
            image_config=types.ImageConfig(aspect_ratio='1:1', image_size='1K'),
        ),
    )
    data = None
    for part in response.parts:
        if getattr(part, 'inline_data', None) and part.inline_data.data:
            data = part.inline_data.data
            break
    if not data:
        raise RuntimeError('Gemini image model returned no image data')
    im = Image.open(io.BytesIO(data)).convert('RGB')
    side = min(im.width, im.height)
    left = (im.width - side) // 2; top = (im.height - side) // 2
    im = im.crop((left, top, left + side, top + side)).resize((SIZE, SIZE))
    safe = ''.join(c if c.isalnum() else '_' for c in post['title'].lower())[:30].strip('_')
    path = OUT / f"{post['run_date']}_{post['slot']}_{index}_{platform}_{safe}.png"
    im.save(path, optimize=True)
    print(f'Professional AI image generated for {platform}: {path} (model {IMAGE_MODEL})')
    return str(path)

def make_professional(post, platform, index, queue_source=None):
    if queue_source is not None:
        try:
            return queue_image(post, platform, index, queue_source)
        except Exception as error:
            print(f'Queue image failed for {platform}, trying AI/template fallback: {error}')
    if genai is not None and types is not None and API_KEY:
        try:
            return ai_image(post, platform, index)
        except Exception as error:
            print(f'AI image failed for {platform}, using template fallback: {error}')
    else:
        print(f'AI image failed for {platform}, using template fallback: Gemini image client or API key unavailable')
    return make(post, platform, index)

def main():
    p = Path('generated_posts.json'); posts = json.loads(p.read_text(encoding='utf-8'))
    if len(posts) != 1: raise ValueError('Expected exactly one post concept per scheduled run')
    for i, post in enumerate(posts, 1):
        queue_source, queue_left = pick_queue_image(post)
        if queue_source is not None:
            post['queue_image'] = queue_source.name
            print(f"Manual image queue: using {queue_source.name}; {queue_left - 1} unused image(s) will remain after this post.")
            if queue_left - 1 <= 10:
                print('WARNING: manual image queue is running low. Add more images to images/queue soon.')
        else:
            post['queue_image'] = ''
            print('Manual image queue is empty; using AI/template fallback. Add images to images/queue.')
        post['image_path'] = make_professional(post, 'linkedin', i, queue_source); post['facebook_image_path'] = make_professional(post, 'facebook', i, queue_source)
        print('LinkedIn image:', post['image_path']); print('Facebook image:', post['facebook_image_path'])
    p.write_text(json.dumps(posts, ensure_ascii=False, indent=2), encoding='utf-8')

if __name__ == '__main__': main()
