"""Posing a block character: one solver for every rig. It works out all joints itself (forward and inverse kinematics) and writes plain keys, so no live constraint can surprise the render.

A rig is described by a Map: which bone plays which part and how long the limbs are. The figure faces -y at yaw 0. Limb bones point down the limb (their y axis), x is the hinge of elbow and knee.
"""
import math
from dataclasses import dataclass, field

import bpy
import numpy as np
from mathutils import Euler, Matrix, Quaternion, Vector

from .core import bag_of, write_curve

X, Y, Z = Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1))
PARTS = ["pelvis", "chest", "head"] + [f"{p}.{s}" for s in "LR" for p in ("upper", "lower", "thigh", "shin", "foot")]


@dataclass
class Map:
    """Bones by part, sizes in the rig's own units."""
    bones: dict
    height: float = 2.0
    head: float = .5
    helpers: dict = field(default_factory=dict)                            # joint bones that keep block limbs closed: elbow.L, knee.L, waist ...
    shoulder_in: float = 0.0                                               # some rigs move slim arms closer to the body by themselves
    hand: float = 0.0                                                      # elbow to end of arm; 0 = measure
    sole: float = 0.0
    elbow_sign: int = 1                                                    # -1 if the hinge axis of the limbs points the other way


def rot(axis, deg):
    return Matrix.Rotation(math.radians(deg), 4, axis)


class Pose:
    """One frame of acting: positions in world metres, angles in degrees.

    at, yaw            where the middle of the feet stands and which way the body faces
    hips               (left, forward, up) shift of the pelvis in metres
    hip, chest, head   (pitch, yaw, roll); pitch > 0 bends forward, yaw > 0 turns to the own left, roll > 0 leans to the own right
    look               (world point, share of the turn, limit in degrees) or None
    hand[s]            ("fk", swing, out, elbow, twist) for a free arm or (world point, pole) for a reach
    foot[s]            (world point of the sole, yaw, pitch)
    lift               whole body off the ground
    """
    __slots__ = ("at", "yaw", "hips", "hip", "chest", "head", "look", "hand", "foot", "lift")

    def __init__(self, at=(0, 0, 0), yaw=0.0):
        self.at, self.yaw = Vector(at), yaw
        self.hips, self.hip, self.chest, self.head = [0.0] * 3, [0.0] * 3, [0.0] * 3, [0.0] * 3
        self.look, self.foot, self.lift = None, {}, 0.0
        self.hand = {"L": ("fk", 4, 5, 10, 0), "R": ("fk", 4, 5, 10, 0)}


class Figure:
    def __init__(self, who, rig, meshes, rig_map, height, face=None):
        self.who, self.rig, self.meshes, self.map, self.face = who, rig, meshes, rig_map, face
        self.scale = height / rig_map.height
        self.rest = {b.name: b.matrix_local.copy() for b in rig.data.bones}
        self.parent = {b.name: b.parent.name if b.parent else None for b in rig.data.bones}
        B, R = rig_map.bones, self.rest
        dist = lambda a, b: (R[B[a]].translation - R[B[b]].translation).length
        self.arm = (dist("upper.L", "lower.L"), rig_map.hand or rig.data.bones[B["lower.L"]].length)
        self.leg = (dist("thigh.L", "shin.L"), rig_map.sole or R[B["shin.L"]].translation.z)
        self.neck = R[B["head"]].translation.copy()
        self.hip_x = abs(R[B["thigh.L"]].translation.x)
        self.rows, self.short = {}, {}

    @property
    def reach(self):
        """Longest leg in world metres."""
        return sum(self.leg) * self.scale

    # ------------------------------------------------------------ solving
    def solve(self, p):
        """Fill self.basis (bone name -> local matrix) and self.M (bone name -> matrix in rig space)."""
        k = self.scale
        W = Matrix.Translation(p.at + Vector((0, 0, p.lift))) @ rot("Z", p.yaw) @ Matrix.Scale(k, 4)
        Wi, B, rest, M, basis = W.inverted(), self.map.bones, self.rest, {}, {}

        def follow(name):
            if name not in M:
                up = self.parent[name]
                M[name] = follow(up) @ rest[up].inverted() @ rest[name] if up else rest[name].copy()
            return M[name]

        def put(name, full):
            m = follow(name)
            basis[name] = m.inverted() @ full
            M[name] = full

        def bend(m, angles, base=None):
            o, A = m.translation, (base or Matrix.Identity(4)).to_3x3()
            pitch, yaw, roll = (math.radians(a) for a in angles)
            R = Matrix.Rotation(yaw, 4, A @ Z) @ Matrix.Rotation(roll, 4, A @ Y) @ Matrix.Rotation(pitch, 4, A @ X)
            return Matrix.Translation(o) @ R @ Matrix.Translation(-o)
        pelvis, chest, head = B["pelvis"], B["chest"], B["head"]
        m = follow(pelvis)
        put(pelvis, Matrix.Translation((p.hips[0] / k, -p.hips[1] / k, p.hips[2] / k)) @ bend(m, p.hip) @ m)
        turn = M[pelvis] @ rest[pelvis].inverted()
        m = follow(chest)
        put(chest, bend(m, p.chest, turn) @ m)
        turn = M[chest] @ rest[chest].inverted()
        m = follow(head)
        a = list(p.head)
        if p.look is not None:
            target, share, limit = p.look
            eye = m.translation + turn.to_3x3() @ Vector((0, 0, .55 * self.map.head))
            d, face = Wi @ Vector(target) - eye, turn.to_3x3() @ -Y
            yaw = (math.degrees(math.atan2(d.x, -d.y)) - math.degrees(math.atan2(face.x, -face.y)) + 180) % 360 - 180
            pitch = math.degrees(math.atan2(-d.z, math.hypot(d.x, d.y))) - math.degrees(math.atan2(-face.z, math.hypot(face.x, face.y)))
            a[0] += max(-48, min(48, pitch * share))
            a[1] += max(-limit, min(limit, yaw * share))
        put(head, bend(m, a, turn) @ m)
        self.short = {}
        for s, g in (("L", 1), ("R", -1)):
            up, lo = B[f"upper.{s}"], B[f"lower.{s}"]
            m = follow(up)
            if self.map.shoulder_in:
                m = M[up] = Matrix.Translation(turn.to_3x3() @ Vector((-g * self.map.shoulder_in, 0, 0))) @ m
            h = p.hand[s]
            if h[0] == "fk":
                _, swing, out, elbow, twist = h
                A = m @ rot("Z", g * out) @ rot("X", -swing) @ rot("Y", -g * twist)
                bent = -max(0, min(118, elbow))
            else:
                A, bent, self.short[s] = self.two_bones(m.translation, Wi @ Vector(h[0]), (Wi.to_3x3() @ Vector(h[1])).normalized(), *self.arm, 1)
            self.limb(up, lo, A, bent, basis, M, self.map.helpers.get(f"elbow.{s}"))
            up, lo, ft = B[f"thigh.{s}"], B[f"shin.{s}"], B.get(f"foot.{s}")
            m = follow(up)
            A, bent, tip = m, 0.0, 0.0
            if s in p.foot:
                sole, fyaw, tip = p.foot[s]
                pole = (Wi.to_3x3() @ Vector((math.sin(math.radians(fyaw)), -math.cos(math.radians(fyaw)), .15))).normalized()
                A, bent, self.short["leg" + s] = self.two_bones(m.translation, Wi @ Vector(sole), pole, *self.leg, -1)
            self.limb(up, lo, A, bent, basis, M, self.map.helpers.get(f"knee.{s}"))
            if ft:                                                         # the sole stays level, or tips by the pitch of the step
                f = M[lo] @ rest[lo].inverted() @ rest[ft]
                loc = f.to_3x3().inverted() @ (Matrix.Rotation(math.radians(tip), 3, X) @ -Z)
                ax, az = math.degrees(math.atan2(loc.z, loc.y)), math.degrees(math.atan2(-loc.x, math.hypot(loc.y, loc.z)))
                ax, az = max(-44, min(44, ax)), max(-30, min(30, az))
                q = Euler((math.radians(ax), 0, math.radians(az))).to_matrix().to_4x4()
                if f"foot.{s}" in self.map.helpers:
                    q = q @ Matrix.Diagonal((1 / math.cos(math.radians(az)), 1, 1 / math.cos(math.radians(ax)), 1))
                basis[ft], M[ft] = q, f @ q
        waist = self.map.helpers.get("waist")
        if waist:
            basis[waist] = Quaternion().slerp(basis[chest].to_quaternion(), .5).to_matrix().to_4x4()
        self.W, self.M, self.basis = W, M, basis
        return basis

    def limb(self, up, lo, A, bent, basis, M, joint):
        rest = self.rest
        basis[up] = M[up].inverted() @ A
        M[up] = A
        f = A @ rest[up].inverted() @ rest[lo]
        basis[lo] = rot("X", bent * self.map.elbow_sign)
        M[lo] = f @ basis[lo]
        if joint:                                                          # the ring of points at the joint sits on the bisector, stretched so both halves keep their thickness
            half = bent / 2
            basis[joint] = rot("X", half) @ Matrix.Diagonal((1, 1, min(1.95, 1 / max(.3, math.cos(math.radians(half)))), 1))

    @staticmethod
    def two_bones(S, T, pole, a, b, sign):
        """Two bones to a point. sign 1 = elbow, -1 = knee. Eases into full stretch, so the joint never snaps. Returns the first bone's matrix, the bend, the missing length."""
        d = T - S
        full, L = a + b, max(d.length, 1e-6)
        soft, room, want = .965 * full, .035 * full, L
        if L > soft:
            L = soft + room * (1 - math.exp(-(L - soft) / room))
        L = max(L, math.sqrt(a * a + b * b + 2 * a * b * math.cos(math.radians(117.9))))
        n = d.normalized() if d.length > 1e-6 else -Z
        side = pole - n * pole.dot(n)
        side = side.normalized() if side.length > 1e-4 else n.orthogonal().normalized()
        ca = max(-1, min(1, (a * a + L * L - b * b) / (2 * a * L)))
        u = n * ca + side * math.sqrt(1 - ca * ca)
        w = (n * L - u * a).normalized()
        bent = math.degrees(math.acos(max(-1, min(1, u.dot(w)))))
        z = (side - u * side.dot(u)).normalized() * sign
        m = Matrix((u.cross(z).normalized(), u, z)).transposed().to_4x4()
        m.translation = S
        return m, -min(118, bent) * sign, max(0.0, want - L)

    # ------------------------------------------------------------ reading back
    def hand(self, s):
        m = self.W @ self.M[self.map.bones[f"lower.{s}"]]
        return m.translation + m.col[1].to_3d().normalized() * self.arm[1] * self.scale

    def sole(self, s):
        m = self.W @ self.M[self.map.bones[f"shin.{s}"]]
        return m.translation + m.col[1].to_3d().normalized() * self.leg[1] * self.scale

    def head(self, up=.55):
        m = self.M[self.map.bones["head"]] @ self.rest[self.map.bones["head"]].inverted()
        return self.W @ m @ (self.neck + Vector((0, 0, up * self.map.head)))

    def chest(self):
        return (self.W @ self.M[self.map.bones["upper.L"]].translation + self.W @ self.M[self.map.bones["upper.R"]].translation) / 2

    def facing(self):
        m = self.M[self.map.bones["head"]] @ self.rest[self.map.bones["head"]].inverted()
        return -((self.W @ m).to_3x3().col[1]).normalized()

    # ------------------------------------------------------------ writing
    def show(self, p):
        """Put the rig itself into a pose, without keys."""
        self.solve(p)
        self.rig.matrix_world = self.W
        for n, m in self.basis.items():
            self.rig.pose.bones[n].matrix_basis = m
        bpy.context.view_layer.update()

    def solve_row(self, row):
        """The joints of a recorded frame again, from its keys."""
        loc, yaw, basis = row
        self.W = Matrix.Translation(loc) @ Matrix.Rotation(yaw, 4, "Z") @ Matrix.Scale(self.scale, 4)
        self.M, self.basis = {}, basis
        rest, k = self.rest, self.map.shoulder_in
        inwards = {self.map.bones["upper.L"]: -k, self.map.bones["upper.R"]: k} if k else {}

        def full(name):
            if name not in self.M:
                up = self.parent[name]
                m = full(up) @ rest[up].inverted() @ rest[name] if up else rest[name].copy()
                if name in inwards:
                    c = self.map.bones["chest"]
                    m = Matrix.Translation((full(c) @ rest[c].inverted()).to_3x3() @ Vector((inwards[name], 0, 0))) @ m
                self.M[name] = m @ basis[name] if name in basis else m
            return self.M[name]
        for n in self.map.bones.values():
            full(n)

    def record(self, f, p):
        self.solve(p)
        self.rows[f] = (self.W.translation.copy(), math.radians(p.yaw), {n: m.copy() for n, m in self.basis.items()})

    def bake(self, jumps=()):
        """One key per frame, thinned where a straight line gives the same. jumps = frames where somebody appears elsewhere."""
        fr = sorted(self.rows)
        rig, held = self.rig, {j - 1 for j in jumps}
        rig.rotation_mode, rig.scale = "XYZ", (self.scale,) * 3
        bag_of(rig, True)
        for i in range(3):
            write_curve(rig, "location", i, fr, [self.rows[f][0][i] for f in fr], held=held)
        write_curve(rig, "rotation_euler", 2, fr, np.unwrap([self.rows[f][1] for f in fr]), held=held)
        total = 0
        for name in self.rows[fr[0]][2]:
            pb = rig.pose.bones[name]
            ms = [self.rows[f][2][name] for f in fr]
            path = f'pose.bones["{bpy.utils.escape_identifier(name)}"].'
            if name == self.map.bones["pelvis"]:
                for i in range(3):
                    total += write_curve(rig, path + "location", i, fr, [m.translation[i] for m in ms], held=held)
            if name in self.map.helpers.values() or ("foot.L" in self.map.helpers and name in (self.map.bones.get("foot.L"), self.map.bones.get("foot.R"))):
                for i in (0, 2):
                    total += write_curve(rig, path + "scale", i, fr, [m.to_scale()[i] for m in ms], held=held)
            if pb.rotation_mode == "QUATERNION":
                q = np.array([m.to_quaternion() for m in ms])
                for i in range(1, len(q)):
                    if q[i] @ q[i - 1] < 0:
                        q[i] = -q[i]
                for i in range(4):
                    total += write_curve(rig, path + "rotation_quaternion", i, fr, q[:, i], held=held)
            else:
                order = pb.rotation_mode if pb.rotation_mode != "AXIS_ANGLE" else "XYZ"
                pb.rotation_mode = order
                e, prev = [], None
                for m in ms:
                    prev = m.to_euler(order, prev) if prev else m.to_euler(order)
                    e.append(prev)
                for i in range(3):
                    total += write_curve(rig, path + "rotation_euler", i, fr, [v[i] for v in e], held=held)
        return total
