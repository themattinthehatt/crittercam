"""Phase 2 classification: run classifier on pending detection jobs and generate derived assets."""

import logging
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image

from crittercam.classifier.base import Classifier, Detection
from crittercam.pipeline.db import mark_job, now

logger = logging.getLogger(__name__)


@dataclass
class ClassifySummary:
    """Summary of a classify run.

    Attributes:
        classified: number of images successfully classified
        errors: mapping of filename to error message for failed images
    """

    classified: int = 0
    errors: dict[str, str] = field(default_factory=dict)


def classify_pending(
    data_root: Path,
    conn: sqlite3.Connection,
    classifier: Classifier,
    crop_padding: float = 0.15,
) -> ClassifySummary:
    """Run classifier on all pending detection jobs and write results to the database.

    For each pending job: runs the classifier, deactivates any prior active detection
    rows for that image, inserts a new detection row, generates a thumbnail and crop
    (if a bbox is present), and marks the job done. On failure, marks the job as error.

    Idempotent: jobs already in 'done' or 'error' state are not reprocessed.

    Args:
        data_root: root directory for the image archive and derived assets
        conn: open database connection
        classifier: classifier implementing the Classifier protocol
        crop_padding: fractional padding added to each side of the detection bbox
            when generating crops, as a proportion of the bbox dimension;
            clamped to image boundary

    Returns:
        ClassifySummary with counts and per-file error details
    """
    summary = ClassifySummary()

    pending = conn.execute(
        '''
        SELECT pj.id AS job_id, pj.media_id, i.path, i.filename
        FROM processing_jobs pj
        JOIN media i ON i.id = pj.media_id
        WHERE pj.job_type = 'detection' AND pj.status = 'pending'
        ORDER BY pj.id
        '''
    ).fetchall()

    for job in pending:
        job_id = job['job_id']
        image_id = job['media_id']
        image_path = data_root / job['path']
        filename = job['filename']

        # skip images whose active detection was human-corrected — those labels
        # are permanent and must survive model reruns (mirrors reidentify_all policy)
        human_row = conn.execute(
            "SELECT id FROM detections"
            " WHERE media_id = :media_id AND is_active = 1"
            "   AND label_assigned_by = 'human'",
            {'media_id': image_id},
        ).fetchone()
        if human_row:
            logger.info(f'skipping {filename}: human label present')
            mark_job(conn, job_id, 'done', completed_at=now())
            conn.commit()
            summary.classified += 1
            continue

        mark_job(conn, job_id, status='running', started_at=now())
        conn.commit()

        try:
            detections = classifier.classify(image_path)
            crop_rel = _generate_crop(
                image_path=image_path,
                image_rel_path=Path(job['path']),
                data_root=data_root,
                detection=detections[0] if detections else None,
                crop_padding=crop_padding,
            )
        except Exception as exc:  # noqa: BLE001 - keep the batch running past unexpected per-item failures
            msg = str(exc)
            logger.error(f'classify failed on {filename}: {msg}')
            mark_job(conn, job_id, 'error', completed_at=now(), error_msg=msg)
            conn.commit()
            summary.errors[filename] = msg
            continue

        ts = now()

        conn.execute(
            'UPDATE detections SET is_active = 0 WHERE media_id = :media_id AND is_active = 1',
            {'media_id': image_id},
        )

        if detections:
            det = detections[0]
            bbox = det.bbox
            conn.execute(
                '''
                INSERT INTO detections
                    (media_id, label, confidence,
                     bbox_x, bbox_y, bbox_w, bbox_h,
                     crop_path, model_name, model_version,
                     label_assigned_by, label_assigned_at,
                     is_active, created_at)
                VALUES (:media_id, :label, :confidence,
                        :bbox_x, :bbox_y, :bbox_w, :bbox_h,
                        :crop_path, :model_name, :model_version,
                        'algorithm', :label_assigned_at,
                        1, :created_at)
                ''',
                {
                    'media_id': image_id,
                    'label': det.label,
                    'confidence': det.confidence,
                    'bbox_x': bbox[0] if bbox else None,
                    'bbox_y': bbox[1] if bbox else None,
                    'bbox_w': bbox[2] if bbox else None,
                    'bbox_h': bbox[3] if bbox else None,
                    'crop_path': str(crop_rel) if crop_rel else None,
                    'model_name': classifier.model_name,
                    'model_version': classifier.model_version,
                    'label_assigned_at': ts,
                    'created_at': ts,
                },
            )

        mark_job(conn, job_id, 'done', completed_at=ts)
        conn.commit()

        summary.classified += 1
        if detections:
            label_final = detections[0].label.split(';')[-1]
            logger.info(f'classified {filename}: {label_final} (confidence={detections[0].confidence:.2f})')
        else:
            logger.info(f'classified {filename}: no prediction')

    return summary


def _generate_crop(
    image_path: Path,
    image_rel_path: Path,
    data_root: Path,
    detection: Detection | None,
    crop_padding: float,
) -> Path | None:
    """Generate a padded detection crop for an image.

    Args:
        image_path: absolute path to the source image
        image_rel_path: path relative to data_root (e.g. media/2026/03/15/IMG_001.jpg)
        data_root: root directory; crop is written under data_root/derived/
        detection: Detection object with bbox for crop generation, or None
        crop_padding: fractional bbox padding for crops

    Returns:
        path to the crop relative to data_root, or None when detection has no bbox
    """
    if detection is None or detection.bbox is None:
        return None

    date_part = image_rel_path.parent.relative_to('media')
    stem = image_rel_path.stem
    derived_dir = data_root / 'derived' / date_part
    derived_dir.mkdir(parents=True, exist_ok=True)

    img = Image.open(image_path)
    img_w, img_h = img.size

    x, y, w, h = detection.bbox
    pad_x = w * crop_padding
    pad_y = h * crop_padding
    x1 = max(0.0, x - pad_x) * img_w
    y1 = max(0.0, y - pad_y) * img_h
    x2 = min(1.0, x + w + pad_x) * img_w
    y2 = min(1.0, y + h + pad_y) * img_h
    crop = img.crop((x1, y1, x2, y2))
    crop_abs = derived_dir / f'{stem}_det001.jpg'
    crop.save(crop_abs, format='JPEG', quality=85)
    return crop_abs.relative_to(data_root)
