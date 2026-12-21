"""Schedule portrait matching; all coordinates and assets use 1280 x 720."""
import logging
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

from core.image import compare_image_rgb
from core.student_catalog import display_name, load_catalog, name_index, normalize_name


ASSET_DIR = Path(__file__).resolve().parents[1] / "src/images/lesson_students"
# Battle Hoshino has two combat forms; either portrait identifies the same student.
STUDENT_FORMS = {student_id: row['lesson_id'] for student_id, row in load_catalog().items()
                 if row.get('lesson_id')}


@lru_cache(maxsize=1)
def load_students():
    logger = logging.getLogger(__name__)
    templates, aliases = {}, {}
    for portrait_id in load_catalog():
        path = ASSET_DIR / (portrait_id + '.png')
        if not path.is_file():
            continue  # Catalog entries do not require lesson portrait assets.
        template = cv2.imread(str(path))
        if template is None:
            logger.warning('Skipping missing lesson portrait: %s', portrait_id)
            continue
        templates[portrait_id] = template
    available = {STUDENT_FORMS.get(portrait_id, portrait_id) for portrait_id in templates}
    for name, portrait_ids in name_index().items():
        candidates = {STUDENT_FORMS.get(portrait_id, portrait_id) for portrait_id in portrait_ids}
        if len(candidates) == 1:
            student_id = next(iter(candidates))
            if student_id in available:
                aliases[name] = student_id
        else:
            aliases[name] = None
    heart = cv2.imread(str(ASSET_DIR / 'heart.png'), cv2.IMREAD_UNCHANGED)
    if heart is None or heart.shape != (27, 29, 4):
        logger.warning('Lesson heart overlay missing or invalid; specified students disabled')
        return {}, {}, None
    return templates, aliases, heart


def resolve_student(name):
    return load_students()[1].get(normalize_name(name))


@lru_cache(maxsize=1)
def student_display_names():
    students = {STUDENT_FORMS.get(student_id, student_id) for student_id in load_catalog()}
    return {student_id: display_name(student_id) for student_id in students}


def _portrait_vector(image):
    """Approximate TM_CCOEFF_NORMED on a thumbnail with each color channel centered."""
    small = cv2.resize(image, (16, 12), interpolation=cv2.INTER_AREA).astype(np.float32).reshape(-1, 3)
    small -= small.mean(axis=0)
    return cv2.normalize(small, None).ravel()


@lru_cache(maxsize=1)
def _portrait_index():
    templates, _, _ = load_students()
    return tuple(templates.items()), np.stack([_portrait_vector(t) for t in templates.values()])


def _candidates(patch):
    # Sample nine positions in the 11x11 search area of a 71x58 portrait.
    # Refine the best 16 at full resolution to retain close runners-up.
    portraits, vectors = _portrait_index()
    offsets = (2, 5, 8)
    samples = np.stack([_portrait_vector(patch[y:y + 58, x:x + 71]) for y in offsets for x in offsets])
    scores = (samples @ vectors.T).max(axis=0)
    return (portraits[i] for i in scores.argsort()[-16:])


def detect_students(frame, region, relationship_count):
    """Return IDs in the owned (pink-heart) slots, rejecting ambiguous matches."""
    if relationship_count <= 0:
        return []
    templates, _, heart = load_students()
    if not templates or heart is None:
        return []
    x, y, right, bottom = region
    # Copy only this block: other recognition and failure screenshots stay intact.
    area = frame[y:bottom, x:right].copy()
    alpha = heart[:, :, 3:4].astype(np.float32) / 255
    found = []
    for slot in range(3):
        # Calibrated card origin (4, 7), heart origin (41, 30), offset (-2, +1).
        hx, hy = 43 + 72 * slot, 38
        h, w = heart.shape[:2]
        roi = area[hy:hy + h, hx:hx + w]
        # Unowned portraits have no heart and must not become invite targets.
        # Same three sample points used by lesson.get_lesson_relationship_counts.
        b, g, r = frame[y + 45, x + 68 + 72 * slot]
        if not (223 <= int(r) <= 255 and 164 <= int(g) <= 224 and 190 <= int(b) <= 230):
            continue
        roi[:] = np.rint(heart[:, :, :3] * alpha + roi * (1 - alpha)).astype(np.uint8)
        patch = area[:, 72 * slot:72 * slot + 81]
        candidates = {}
        for portrait_id, template in _candidates(patch):
            scores = cv2.matchTemplate(patch, template, cv2.TM_CCOEFF_NORMED)
            _, score, _, pos = cv2.minMaxLoc(scores)
            student_id = STUDENT_FORMS.get(portrait_id, portrait_id)
            if student_id not in candidates or score > candidates[student_id][0]:
                candidates[student_id] = (score, student_id, portrait_id, pos)
        ranking = sorted(candidates.values(), reverse=True)
        score, student_id, portrait_id, (px, py) = ranking[0]
        if score < 0.75 or (len(ranking) > 1 and score - ranking[1][0] < 0.1):
            continue
        template = templates[portrait_id]
        th, tw = template.shape[:2]
        if compare_image_rgb(template, patch[py:py + th, px:px + tw], rgb_diff=20):
            found.append(student_id)
        if len(found) >= relationship_count:
            break
    return found
