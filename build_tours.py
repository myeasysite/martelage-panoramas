import argparse
import csv
import math
import re
import xml.etree.ElementTree as ET
from html import escape
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps


FACES = ('front', 'right', 'back', 'left', 'up', 'down')
TILE = 512
IMAGE_TYPES = {'.jpg', '.jpeg', '.png'}
SLUG = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,49}\Z')
EXPLICIT_SCENE = re.compile(r'pano[0-9]+\Z', re.IGNORECASE | re.ASCII)
# The reference camera export is 27,028 × 13,514 pixels.
MAX_PIXELS = 400_000_000
Image.MAX_IMAGE_PIXELS = MAX_PIXELS


def jpeg(image, path, quality=88):
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, 'JPEG', quality=quality)


def cube_tile(pixels, face, size, left, top, width, height):
    u = ((np.arange(left, left + width, dtype='float32') + .5) * (2 / size) - 1)[None, :]
    v = ((np.arange(top, top + height, dtype='float32') + .5) * (2 / size) - 1)[:, None]
    one = np.float32(1)
    vectors = ((u, -v, one), (one, -v, -u), (-u, -v, -one), (-one, -v, u),
               (u, one, v), (u, -one, -v))
    x, y, z = vectors[face]
    source_height, source_width = pixels.shape[:2]
    sx = (np.arctan2(x, z) / (2 * np.pi) + .5) * source_width - .5
    sy = (.5 - np.arctan2(y, np.hypot(x, z)) / np.pi) * source_height - .5
    x0 = np.floor(sx).astype('int32')
    y0 = np.floor(sy).astype('int32')
    xf = (sx - x0).astype('float32')[..., None]
    yf = (sy - y0).astype('float32')[..., None]
    x1 = (x0 + 1) % source_width
    x0 %= source_width
    y1 = np.clip(y0 + 1, 0, source_height - 1)
    y0 = np.clip(y0, 0, source_height - 1)
    upper = pixels[y0, x0] * (1 - xf) + pixels[y0, x1] * xf
    lower = pixels[y1, x0] * (1 - xf) + pixels[y1, x1] * xf
    return Image.fromarray(np.rint(upper * (1 - yf) + lower * yf).astype('uint8'))


def render_panorama(file, output, max_face):
    with Image.open(file) as original:
        width, height = original.size
        if width * height > MAX_PIXELS:
            raise ValueError(f'{file.name}: зображення перевищує 400 млн пікселів.')
        rotated = original.getexif().get(274, 1) in (5, 6, 7, 8)
        if rotated:
            width, height = height, width
        if width != 2 * height or width < 512:
            raise ValueError(f'{file.name}: очікується сферичне зображення 360×180° зі співвідношенням 2:1 від 512×256 пікселів.')
        target = (max_face * 4, max_face * 2)
        original.draft('RGB', target[::-1] if rotated else target)
        image = ImageOps.exif_transpose(original).convert('RGB')
    # Keep the source working set bounded even for very large camera exports.
    image.thumbnail(target, Image.Resampling.LANCZOS)
    pixels = np.asarray(image)
    face_size = min(max_face, max(TILE, 2 ** math.ceil(math.log2(width / 4))))
    sizes = [TILE * 2 ** i for i in range((face_size // TILE).bit_length())]
    preview = Image.new('RGB', (256, 256 * len(FACES)))
    for face in range(len(FACES)):
        full = Image.new('RGB', (face_size, face_size))
        for top in range(0, face_size, TILE):
            for left in range(0, face_size, TILE):
                full.paste(cube_tile(pixels, face, face_size, left, top, TILE, TILE), (left, top))
        preview.paste(full.resize((256, 256), Image.Resampling.LANCZOS), (0, face * 256))
        for level, size in enumerate(sizes):
            scaled = full if size == face_size else full.resize((size, size), Image.Resampling.LANCZOS)
            for row, top in enumerate(range(0, size, TILE)):
                for col, left in enumerate(range(0, size, TILE)):
                    jpeg(scaled.crop((left, top, left + TILE, top + TILE)),
                         output / str(face) / str(level) / f'{row}_{col}.jpg')
    jpeg(preview, output / 'preview.jpg', 83)
    jpeg(image.resize((256, 128), Image.Resampling.LANCZOS), output / 'thumbnail.jpg', 82)
    return sizes


def scene_names(photos):
    explicit = [photo.stem for photo in photos if EXPLICIT_SCENE.fullmatch(photo.stem)]
    reserved = {name.lower() for name in explicit}
    if len(reserved) != len(explicit):
        raise ValueError('У турі є повторені імена сцен. Krpano вважає Pano21 і pano21 одним іменем.')
    names = []
    for number, photo in enumerate(photos, 1):
        if EXPLICIT_SCENE.fullmatch(photo.stem):
            names.append(photo.stem)
        else:
            sequential = f'pano{number}'
            names.append(f'pano_{number}' if sequential in reserved else sequential)
    return names


def build_tour(folder, site, max_face):
    slug = folder.name
    if not SLUG.fullmatch(slug):
        raise ValueError(f'{slug}: назва папки має містити до 50 латинських літер, цифр, дефісів або підкреслень.')
    photos = sorted((file for file in folder.iterdir() if file.is_file() and file.suffix.lower() in IMAGE_TYPES),
                    key=lambda file: file.name.casefold())
    if not photos:
        raise ValueError(f'{slug}: додайте хоча б одне зображення JPG або PNG.')
    names = scene_names(photos)
    angles = {}
    settings = folder / 'orientation.csv'
    if settings.is_file():
        with settings.open(encoding='utf-8-sig', newline='') as handle:
            for row in csv.DictReader(handle):
                filename, heading = row['filename'], float(row['heading'])
                if filename in angles or not math.isfinite(heading):
                    raise ValueError(f'{slug}/orientation.csv: неправильний або повторний запис {filename}.')
                angles[filename] = heading % 360
        if missing := angles.keys() - {photo.name for photo in photos}:
            raise ValueError(f'{slug}/orientation.csv: немає фото {", ".join(sorted(missing))}.')

    data = site / slug / f'{slug}data'
    data.mkdir(parents=True)
    root = ET.Element('krpano', version='1.19-pr16', onstart='startup', logkey='false',
                      projecttitleid='project_title')
    messages = ET.Element('krpano')
    core = ET.Element('krpano', tour_language='en')
    ET.SubElement(core, 'action', name='mainloadsceneStartup').text = 'loadscene(%1, null, MERGE);'
    ET.SubElement(core, 'action', name='mainloadscene').text = 'loadscene(%1, null, MERGE, BLEND(0.5));'
    ET.SubElement(messages, 'data', name='en_project_title').text = slug
    ET.SubElement(root, 'include', url=f'%FIRSTXML%/{slug}_core.xml')
    ET.SubElement(root, 'include', url=f'%FIRSTXML%/{slug}_messages_en.xml')
    ET.SubElement(root, 'action', name='startup').text = (
        'if(scene[get(startscene)].name === null, copy(startscene,s));'
        ' if(scene[get(startscene)].name === null, copy(startscene,scene[0].name));'
        ' mainloadsceneStartup(get(startscene));')
    for number, (photo, scene_id) in enumerate(zip(photos, names, strict=True), 1):
        print(f'{slug} / {number}: {photo.name}', flush=True)
        asset_folder = f'panorama_{number:03d}'
        sizes = render_panorama(photo, data / asset_folder, max_face)
        heading = f'{angles.get(photo.name, 0):g}'
        scene = ET.SubElement(root, 'scene', name=scene_id, heading=heading, title=photo.stem,
                              thumburl=f'%FIRSTXML%/{asset_folder}/thumbnail.jpg', titleid=f'{scene_id}_title',
                              multires='true', planar='false', full360='true', video='false')
        ET.SubElement(messages, 'data', name=f'en_{scene_id}_title').text = photo.stem
        ET.SubElement(scene, 'panoview', h='0', v='0', fov='90', hmin='-180', hmax='180', vmin='-90', vmax='90', fovmax='90')
        ET.SubElement(scene, 'view', hlookat='0', vlookat='0', fov='90', fovmin='15', fovmax='90', fovtype='VFOV')
        ET.SubElement(scene, 'preview', url=f'%FIRSTXML%/{asset_folder}/preview.jpg', type='CUBESTRIP', striporder='FRBLUD')
        image = ET.SubElement(scene, 'image', type='CUBE', multires='true', baseindex='0', tilesize=str(TILE))
        for level in reversed(range(len(sizes))):
            level_xml = ET.SubElement(image, 'level', tiledimagewidth=str(sizes[level]), tiledimageheight=str(sizes[level]))
            for index, face in enumerate(FACES):
                ET.SubElement(level_xml, face, url=f'{asset_folder}/{index}/{level}/%v_%u.jpg')
    for tree, name in ((root, slug), (core, f'{slug}_core'), (messages, f'{slug}_messages_en')):
        ET.indent(tree)
        ET.ElementTree(tree).write(data / f'{name}.xml', encoding='utf-8', xml_declaration=True)
    return slug, list(zip((photo.name for photo in photos), names, strict=True))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('source', type=Path)
    parser.add_argument('site', type=Path)
    parser.add_argument('--max-face', type=int, default=4096, choices=(512, 1024, 2048, 4096))
    args = parser.parse_args()
    folders = sorted(path for path in args.source.iterdir() if path.is_dir())
    if not folders:
        parser.error('У папці джерела не знайдено папок із турами.')
    if args.site.exists():
        parser.error('Потрібна нова папка для експорту.')
    tours = [build_tour(folder, args.site, args.max_face) for folder in folders]
    sections = []
    for slug, photos in tours:
        path = f'{slug}/{slug}data'
        photos_html = ''.join(f'<li>{escape(photo)} · <code>{escape(scene)}</code></li>' for photo, scene in photos)
        sections.append(f'<section><h2>{slug}</h2><dl><dt>Шлях</dt><dd><code data-path="{path}"></code></dd>'
                        f'<dt>Ім’я</dt><dd><code>{slug}</code></dd></dl><a href="{path}/{slug}.xml">XML туру</a>'
                        f'<h3>Порядок панорам</h3><ol>{photos_html}</ol></section>')
    html = '''<!doctype html><html lang="uk"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Панорами Martelage</title>
<style>body{font:1rem/1.5 system-ui,sans-serif;color:#203526;background:#f4f7f2;max-width:52rem;margin:auto;padding:2rem 1rem}
section{border:1px solid #cbd8c6;background:#fff;padding:1rem 1.5rem;margin:1rem 0;border-radius:.6rem}h2{margin-top:0}
dt{font-weight:bold}dd{margin:0 0 .6rem}code{overflow-wrap:anywhere}a{color:#245d39}</style>
<h1>Панорами Martelage</h1>'''
    script = '''<script>for (const field of document.querySelectorAll('[data-path]')) {
field.textContent = new URL(field.dataset.path, document.baseURI).href; }</script></html>'''
    (args.site / 'index.html').write_text(html + ''.join(sections) + script, encoding='utf-8')
    if sum(path.stat().st_size for path in args.site.rglob('*') if path.is_file()) > 1_000_000_000:
        parser.error('Обсяг сайту перевищує 1 ГБ. Зменште --max-face або кількість турів.')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, Image.DecompressionBombError) as error:
        raise SystemExit(str(error)) from None
