from assembly.layout import MissingLayoutReference, layout_revisions
from assembly.placement import Face
from assembly.storage import get_layout
from proofs.composite import compose_both_faces
from proofs.storage import insert_proof


class StaleProofRequest(Exception):
    def __init__(self, current):
        super().__init__('出样页所见版次或审阅面已变化，请复看当前校样')
        self.current = current


def _current_layout(db, work):
    layout = get_layout(db, work)
    if layout is None:
        raise MissingLayoutReference('找不到工作装配')
    return layout


def _current_faces(db, layout):
    revisions = layout_revisions(db, layout.placements)
    return compose_both_faces(layout, revisions)


def preview_proof(db, work):
    layout = _current_layout(db, work)
    return layout, _current_faces(db, layout)


def issue_proof(db, work, seen_version, face):
    layout = _current_layout(db, work)
    face = Face(face)
    if seen_version != layout.version or face != layout.face:
        raise StaleProofRequest(layout)
    return insert_proof(db, layout, face, _current_faces(db, layout))
