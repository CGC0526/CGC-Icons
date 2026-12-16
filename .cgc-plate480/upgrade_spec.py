from pathlib import Path
p=Path('scripts/apple_photo_corner.py')
s=p.read_text(); old='CANONICAL_BOX = (24, 24, 488, 488)'
assert s.count(old)==1
p.write_text(s.replace(old,'LEGACY_CANONICAL_BOX = (24, 24, 488, 488)\nCANONICAL_BOX = (16, 16, 496, 496)'))
p=Path('scripts/stable_visual_review.py')
s=p.read_text(); assert 'STENCIL_PROFILE, CANONICAL_BOX, mask' in s
s=s.replace('STENCIL_PROFILE, CANONICAL_BOX, mask','STENCIL_PROFILE, CANONICAL_BOX, LEGACY_CANONICAL_BOX, mask')
s=s.replace('box = row.get("corner_box", list(CANONICAL_BOX))','box = row.get("corner_box", list(LEGACY_CANONICAL_BOX))')
s=s.replace('canonical 464px continuous outline','canonical 480px continuous outline')
p.write_text(s)
p=Path('tests/test_continuous_corners.py');s=p.read_text();s=s.replace('canonical 464px','canonical 480px').replace('[16, 16, 496, 496]','[24, 24, 488, 488]');p.write_text(s)
p=Path('IconSet/Qure-Color-Apps/DESIGN-STANDARD.md');s=p.read_text()
assert s.count('新增圆角方底统一为 464 × 464 px，四边各留 24 px')==1 and s.count('新制方底的 464 px、四边 24 px')==1
s=s.replace('新增圆角方底统一为 464 × 464 px，四边各留 24 px','新增圆角方底统一为 480 × 480 px，四边各留 16 px')
s=s.replace('新制方底的 464 px、四边 24 px','新制方底的 480 px、四边 16 px')
s=s.replace('把新制圆角方底定为 464 px，商标图案、原生异形和透明标志仍按视觉重量单独校准。','最初把新制圆角方底定为 464 px，后经维护者确认把统一方底放大到 480 px。商标图案、原生异形和透明标志仍按视觉重量单独校准。')
p.write_text(s)
