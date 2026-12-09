#!/usr/bin/env python3
"""
🦴 KinematicRig: Kinematic Anchor Scene Graph & Topological Snapping Engine
Antigravity-OS Universal Creative Subsystem

Provides:
  - SE(2) 2D rigid hierarchical transformations (translation, rotation, uniform scale).
  - Parametric arc-length boundary docking sockets (position, outward normal, tangent).
  - Coincident boundary subsegment anchoring for accessories (collars, belts, bells, limbs, eyes)
    guaranteeing 0.0px air gaps against parent hulls.
  - Scene graph traversal and conversion into executable stroke primitives for HybridPainter.
"""

import math
from typing import Tuple, List, Dict, Any, Optional, Union
import numpy as np


class SE2Transform:
    """
    Special Euclidean Group SE(2) 2D Rigid Transformation with optional uniform scale.
    Represents:
        [ s*cos(theta)  -s*sin(theta)   x ]
        [ s*sin(theta)   s*cos(theta)   y ]
        [      0               0        1 ]
    """

    def __init__(self, x: float = 0.0, y: float = 0.0, theta: float = 0.0, scale: float = 1.0):
        self.x = float(x)
        self.y = float(y)
        self.theta = float(theta)  # in radians
        self.scale = float(scale)

    def to_matrix(self) -> np.ndarray:
        """Returns 3x3 homogeneous transformation matrix."""
        c = math.cos(self.theta) * self.scale
        s = math.sin(self.theta) * self.scale
        return np.array([
            [c, -s, self.x],
            [s,  c, self.y],
            [0.0, 0.0, 1.0]
        ], dtype=np.float64)

    @classmethod
    def from_matrix(cls, mat: np.ndarray) -> 'SE2Transform':
        """Constructs an SE2Transform from a 3x3 homogeneous matrix."""
        x = float(mat[0, 2])
        y = float(mat[1, 2])
        c = float(mat[0, 0])
        s = float(mat[1, 0])
        scale = math.hypot(c, s)
        theta = math.atan2(s, c)
        return cls(x=x, y=y, theta=theta, scale=scale)

    def compose(self, child: 'SE2Transform') -> 'SE2Transform':
        """
        Composes parent (self) with child (child local frame):
        T_global = T_parent @ T_child
        """
        cos_t = math.cos(self.theta)
        sin_t = math.sin(self.theta)

        new_x = self.x + self.scale * (child.x * cos_t - child.y * sin_t)
        new_y = self.y + self.scale * (child.x * sin_t + child.y * cos_t)
        new_theta = self.theta + child.theta
        new_scale = self.scale * child.scale
        return SE2Transform(x=new_x, y=new_y, theta=new_theta, scale=new_scale)

    def apply(self, point: Union[Tuple[float, float], List[float], np.ndarray]) -> Tuple[float, float]:
        """Transforms a single 2D point (x, y)."""
        px, py = float(point[0]), float(point[1])
        cos_t = math.cos(self.theta)
        sin_t = math.sin(self.theta)
        gx = self.x + self.scale * (px * cos_t - py * sin_t)
        gy = self.y + self.scale * (px * sin_t + py * cos_t)
        return (gx, gy)

    def apply_batch(self, points: np.ndarray) -> np.ndarray:
        """Transforms an (N, 2) array of 2D points."""
        if points is None or len(points) == 0:
            return np.empty((0, 2), dtype=np.float64)
        pts = np.asarray(points, dtype=np.float64)
        cos_t = math.cos(self.theta)
        sin_t = math.sin(self.theta)
        rot = np.array([
            [cos_t, -sin_t],
            [sin_t,  cos_t]
        ], dtype=np.float64)
        transformed = (pts @ rot.T) * self.scale + np.array([self.x, self.y], dtype=np.float64)
        return transformed

    def inverse(self) -> 'SE2Transform':
        """Computes the analytical inverse of the transformation."""
        inv_scale = 1.0 / self.scale if self.scale != 0.0 else 1.0
        cos_t = math.cos(self.theta)
        sin_t = math.sin(self.theta)

        inv_x = -inv_scale * (self.x * cos_t + self.y * sin_t)
        inv_y = -inv_scale * (-self.x * sin_t + self.y * cos_t)
        inv_theta = -self.theta
        return SE2Transform(x=inv_x, y=inv_y, theta=inv_theta, scale=inv_scale)

    def __repr__(self) -> str:
        return f"SE2Transform(x={self.x:.2f}, y={self.y:.2f}, theta={math.degrees(self.theta):.1f}°, scale={self.scale:.2f})"


class DockingSocket:
    """
    Represents an arc-length parameterized boundary attachment socket.
    """

    def __init__(
        self,
        name: str,
        arc_length_u: float = 0.0,
        position: Tuple[float, float] = (0.0, 0.0),
        normal: Tuple[float, float] = (0.0, -1.0),
        tangent: Tuple[float, float] = (1.0, 0.0),
        angle: Optional[float] = None,
        tag: str = ""
    ):
        self.name = str(name)
        self.arc_length_u = float(arc_length_u)
        self.position = (float(position[0]), float(position[1]))
        self.normal = (float(normal[0]), float(normal[1]))
        self.tangent = (float(tangent[0]), float(tangent[1]))
        self.angle = float(angle if angle is not None else math.atan2(self.normal[1], self.normal[0]))
        self.tag = str(tag)

    def transform(self, transform: SE2Transform) -> 'DockingSocket':
        """Transforms socket to another coordinate frame."""
        g_pos = transform.apply(self.position)
        cos_t = math.cos(transform.theta)
        sin_t = math.sin(transform.theta)
        nx = self.normal[0] * cos_t - self.normal[1] * sin_t
        ny = self.normal[0] * sin_t + self.normal[1] * cos_t
        tx = self.tangent[0] * cos_t - self.tangent[1] * sin_t
        ty = self.tangent[0] * sin_t + self.tangent[1] * cos_t
        new_angle = self.angle + transform.theta
        return DockingSocket(
            name=self.name,
            arc_length_u=self.arc_length_u,
            position=g_pos,
            normal=(nx, ny),
            tangent=(tx, ty),
            angle=new_angle,
            tag=self.tag
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "arc_length_u": self.arc_length_u,
            "position": self.position,
            "normal": self.normal,
            "tangent": self.tangent,
            "angle": self.angle,
            "tag": self.tag
        }

    def __repr__(self) -> str:
        return f"DockingSocket({self.name} @ u={self.arc_length_u:.3f}, pos=({self.position[0]:.1f}, {self.position[1]:.1f}))"


class KinematicNode:
    """
    A hierarchical node in the KinematicAnchorTree scene graph.
    """

    def __init__(
        self,
        name: str,
        local_transform: Optional[SE2Transform] = None,
        boundary_points: Optional[Union[List[Tuple[float, float]], np.ndarray]] = None,
        category: str = "hull"
    ):
        self.name = str(name)
        self.local_transform = local_transform if local_transform is not None else SE2Transform()
        self.category = str(category)

        self.parent: Optional['KinematicNode'] = None
        self.children: List['KinematicNode'] = []
        self.sockets: Dict[str, DockingSocket] = {}

        if boundary_points is not None:
            self.boundary_points = np.asarray(boundary_points, dtype=np.float64)
        else:
            self.boundary_points = np.empty((0, 2), dtype=np.float64)

        self.contact_points: Optional[np.ndarray] = None
        self.coincident_subsegment_range: Optional[Tuple[float, float]] = None
        self.strokes: List[Dict[str, Any]] = []

    def set_boundary(self, points: Union[List[Tuple[float, float]], np.ndarray]):
        """Sets closed boundary polygon vertices in local frame."""
        self.boundary_points = np.asarray(points, dtype=np.float64)

    def get_global_transform(self) -> SE2Transform:
        """Computes concatenated global SE(2) transform from root to this node."""
        chain = []
        curr: Optional['KinematicNode'] = self
        while curr is not None:
            chain.append(curr.local_transform)
            curr = curr.parent

        global_tf = SE2Transform()
        for tf in reversed(chain):
            global_tf = global_tf.compose(tf)
        return global_tf

    def get_global_boundary(self) -> np.ndarray:
        """Returns boundary vertices transformed into global scene coordinates."""
        if len(self.boundary_points) == 0:
            return np.empty((0, 2), dtype=np.float64)
        gt = self.get_global_transform()
        return gt.apply_batch(self.boundary_points)

    def get_global_contact_points(self) -> Optional[np.ndarray]:
        """Returns contact points transformed into global scene coordinates."""
        if self.contact_points is None or len(self.contact_points) == 0:
            return None
        gt = self.get_global_transform()
        return gt.apply_batch(self.contact_points)

    def get_global_socket(self, socket_name: str) -> DockingSocket:
        """Returns the named docking socket transformed to global coordinates."""
        if socket_name not in self.sockets:
            raise KeyError(f"Socket '{socket_name}' not found on node '{self.name}'. Available: {list(self.sockets.keys())}")
        gt = self.get_global_transform()
        return self.sockets[socket_name].transform(gt)

    def compute_boundary_arc_lengths(self) -> Tuple[np.ndarray, float]:
        """Computes cumulative arc-lengths along the closed boundary contour."""
        pts = self.boundary_points
        if len(pts) < 2:
            return np.zeros(1), 0.0

        diffs = pts[1:] - pts[:-1]
        closing_diff = pts[0] - pts[-1]
        all_diffs = np.vstack([diffs, closing_diff])
        segment_lengths = np.hypot(all_diffs[:, 0], all_diffs[:, 1])

        cum_lengths = np.zeros(len(pts) + 1, dtype=np.float64)
        cum_lengths[1:] = np.cumsum(segment_lengths)
        total_len = float(cum_lengths[-1])
        return cum_lengths, total_len

    def sample_boundary_at_u(self, u: float) -> Tuple[Tuple[float, float], Tuple[float, float], Tuple[float, float]]:
        """
        Samples the boundary at normalized arc-length parameter u in [0.0, 1.0].
        Returns:
          (position, tangent, outward_normal)
        """
        pts = self.boundary_points
        if len(pts) < 2:
            return (0.0, 0.0), (1.0, 0.0), (0.0, 1.0)

        u_norm = float(u) % 1.0
        cum_lengths, total_len = self.compute_boundary_arc_lengths()
        if total_len == 0.0:
            return (float(pts[0][0]), float(pts[0][1])), (1.0, 0.0), (0.0, 1.0)

        target_s = u_norm * total_len
        closed_pts = np.vstack([pts, pts[0:1]])
        idx = int(np.searchsorted(cum_lengths, target_s, side="right")) - 1
        idx = max(0, min(idx, len(pts) - 1))

        s0 = cum_lengths[idx]
        s1 = cum_lengths[idx + 1]
        seg_len = s1 - s0

        t = (target_s - s0) / seg_len if seg_len > 1e-9 else 0.0
        t = max(0.0, min(1.0, t))

        p_start = closed_pts[idx]
        p_end = closed_pts[idx + 1]
        pos = p_start + t * (p_end - p_start)

        dx = p_end[0] - p_start[0]
        dy = p_end[1] - p_start[1]
        norm = math.hypot(dx, dy)
        if norm > 1e-9:
            tx, ty = dx / norm, dy / norm
        else:
            tx, ty = 1.0, 0.0

        xs = pts[:, 0]
        ys = pts[:, 1]
        signed_area = 0.5 * np.sum(xs * np.roll(ys, -1) - ys * np.roll(xs, -1))
        if signed_area >= 0:
            nx, ny = ty, -tx
        else:
            nx, ny = -ty, tx

        return (float(pos[0]), float(pos[1])), (tx, ty), (nx, ny)

    def add_docking_socket(self, name: str, arc_length_u: float, tag: str = "") -> DockingSocket:
        """Creates and registers a docking socket at normalized parameter u."""
        pos, tangent, normal = self.sample_boundary_at_u(arc_length_u)
        socket = DockingSocket(
            name=name,
            arc_length_u=arc_length_u,
            position=pos,
            normal=normal,
            tangent=tangent,
            tag=tag
        )
        self.sockets[name] = socket
        return socket

    def get_boundary_subsegment(
        self,
        u_start: float,
        u_end: float,
        num_samples: int = 50
    ) -> np.ndarray:
        """Extracts an exact coincident subsegment of the boundary between u_start and u_end."""
        num_samples = max(2, num_samples)
        if u_end >= u_start:
            u_vals = np.linspace(u_start, u_end, num_samples)
        else:
            span = (1.0 - u_start) + u_end
            fracs = np.linspace(0.0, 1.0, num_samples)
            u_vals = (u_start + fracs * span) % 1.0

        subsegment_pts = []
        for u in u_vals:
            pos, _, _ = self.sample_boundary_at_u(u)
            subsegment_pts.append(pos)
        return np.array(subsegment_pts, dtype=np.float64)


class KinematicAnchorTree:
    """
    Scene graph engine managing SE(2) hierarchical attachments, arc-length docking sockets,
    and coincident boundary subsegment anchoring with verified 0.0px air gaps.
    """

    def __init__(self, name: str = "root"):
        self.name = name
        self.root = KinematicNode(name=name, local_transform=SE2Transform())
        self.nodes: Dict[str, KinematicNode] = {name: self.root}

    def add_node(self, node: KinematicNode, parent_name: Optional[str] = None):
        """Adds a node to the tree under the specified parent (default: root)."""
        p_name = parent_name if parent_name is not None else self.root.name
        if p_name not in self.nodes:
            raise KeyError(f"Parent node '{p_name}' does not exist in scene graph.")
        parent_node = self.nodes[p_name]
        node.parent = parent_node
        parent_node.children.append(node)
        self.nodes[node.name] = node

    def get_node(self, name: str) -> KinematicNode:
        """Retrieves a node by name."""
        if name not in self.nodes:
            raise KeyError(f"Node '{name}' not found in KinematicAnchorTree. Available: {list(self.nodes.keys())}")
        return self.nodes[name]

    def attach_at_socket(
        self,
        child_name: str,
        parent_name: str,
        socket_name: str,
        align_normal: bool = True,
        normal_offset: float = 0.0
    ):
        """
        Attaches child_name to parent_name at socket_name.
        The child local origin is placed at socket position + normal_offset * normal.
        Guarantees 0.0px gap when normal_offset == 0.0.
        """
        parent = self.get_node(parent_name)
        child = self.get_node(child_name)
        if socket_name not in parent.sockets:
            raise KeyError(f"Socket '{socket_name}' not on parent '{parent_name}'.")

        socket = parent.sockets[socket_name]
        px = socket.position[0] + normal_offset * socket.normal[0]
        py = socket.position[1] + normal_offset * socket.normal[1]
        rot = socket.angle if align_normal else 0.0

        child.local_transform = SE2Transform(x=px, y=py, theta=rot, scale=1.0)
        # In child frame, contact point that touches socket (0.0, 0.0) is:
        child.contact_points = np.array([[0.0, 0.0]], dtype=np.float64)

        if child.parent != parent:
            if child.parent is not None and child in child.parent.children:
                child.parent.children.remove(child)
            child.parent = parent
            parent.children.append(child)

    def attach_coincident_subsegment(
        self,
        child_name: str,
        parent_name: str,
        u_start: float,
        u_end: float,
        depth: float = 12.0,
        num_samples: int = 50,
        create_socket: Optional[str] = "dock_bottom"
    ) -> np.ndarray:
        """
        Topological Snapping Engine:
        Attaches an accessory (e.g. collar, belt) to a parent hull by extracting the exact
        boundary subsegment between arc-length parameters u_start and u_end.
        The contact edge of the child is identical to the parent subsegment, guaranteeing 0.0px gap.
        """
        parent = self.get_node(parent_name)
        child = self.get_node(child_name)

        contact_pts = parent.get_boundary_subsegment(u_start, u_end, num_samples=num_samples)

        u_vals = np.linspace(u_start, u_end, len(contact_pts)) if u_end >= u_start else np.linspace(0, 1, len(contact_pts))
        outer_pts = []
        for i, pt in enumerate(contact_pts):
            u_param = u_vals[i]
            _, _, normal = parent.sample_boundary_at_u(u_param)
            ext_x = pt[0] + depth * normal[0]
            ext_y = pt[1] + depth * normal[1]
            outer_pts.append((ext_x, ext_y))

        outer_pts = np.array(outer_pts, dtype=np.float64)
        accessory_boundary = np.vstack([contact_pts, outer_pts[::-1]])

        child.local_transform = SE2Transform(x=0.0, y=0.0, theta=0.0, scale=1.0)
        child.set_boundary(accessory_boundary)
        child.contact_points = contact_pts.copy()
        child.coincident_subsegment_range = (u_start, u_end)

        if child.parent != parent:
            if child.parent is not None and child in child.parent.children:
                child.parent.children.remove(child)
            child.parent = parent
            parent.children.append(child)

        if create_socket:
            mid_idx = len(outer_pts) // 2
            outer_mid = outer_pts[mid_idx]
            u_mid = (u_start + u_end) / 2.0
            _, _, norm_mid = parent.sample_boundary_at_u(u_mid)
            child.sockets[create_socket] = DockingSocket(
                name=create_socket,
                arc_length_u=0.5,
                position=(float(outer_mid[0]), float(outer_mid[1])),
                normal=norm_mid,
                tangent=(-norm_mid[1], norm_mid[0]),
                tag="accessory_dock"
            )

        return contact_pts

    def measure_gap(self, parent_name: str, child_name: str) -> Dict[str, Any]:
        """
        Measures the physical air gap between a child accessory and its parent hull in global space.
        Returns:
          max_gap_px, min_gap_px, mean_gap_px, is_zero_gap (< 1e-4).
        """
        parent = self.get_node(parent_name)
        child = self.get_node(child_name)

        g_parent_bnd = parent.get_global_boundary()
        g_child_contacts = child.get_global_contact_points()

        if g_child_contacts is None or len(g_child_contacts) == 0:
            origin = child.get_global_transform().apply((0.0, 0.0))
            g_child_contacts = np.array([origin], dtype=np.float64)

        if len(g_parent_bnd) < 2:
            return {
                "parent": parent_name,
                "child": child_name,
                "min_gap_px": 0.0,
                "max_gap_px": 0.0,
                "mean_gap_px": 0.0,
                "is_zero_gap": True,
                "sample_count": len(g_child_contacts)
            }

        p_starts = g_parent_bnd
        p_ends = np.vstack([g_parent_bnd[1:], g_parent_bnd[0:1]])
        seg_vecs = p_ends - p_starts
        seg_lens_sq = np.sum(seg_vecs ** 2, axis=1)

        distances = []
        for cpt in g_child_contacts:
            cpt_vecs = cpt - p_starts
            dots = np.sum(cpt_vecs * seg_vecs, axis=1)
            t_vals = np.clip(np.where(seg_lens_sq > 1e-12, dots / seg_lens_sq, 0.0), 0.0, 1.0)
            closest_pts = p_starts + t_vals[:, np.newaxis] * seg_vecs
            seg_dists = np.hypot(cpt[0] - closest_pts[:, 0], cpt[1] - closest_pts[:, 1])
            distances.append(np.min(seg_dists))

        dists = np.array(distances)
        min_g = float(np.min(dists))
        max_g = float(np.max(dists))
        mean_g = float(np.mean(dists))

        return {
            "parent": parent_name,
            "child": child_name,
            "min_gap_px": round(min_g, 6),
            "max_gap_px": round(max_g, 6),
            "mean_gap_px": round(mean_g, 6),
            "is_zero_gap": max_g < 1e-4,
            "sample_count": len(g_child_contacts)
        }

    def generate_all_strokes(self, canvas_origin: Tuple[float, float] = (0.0, 0.0)) -> List[Dict[str, Any]]:
        """
        Traverses the scene graph and compiles all nodes and accessories into
        executable stroke dictionaries ready for actuation / HybridPainter.
        """
        ox, oy = canvas_origin
        all_strokes = []

        for node_name, node in self.nodes.items():
            if node == self.root:
                continue

            gt = node.get_global_transform()
            bnd = node.get_global_boundary()

            if len(bnd) >= 3:
                step_size = max(1, len(bnd) // 8)
                for i in range(0, len(bnd), step_size):
                    p0 = bnd[i]
                    p2 = bnd[(i + step_size) % len(bnd)]
                    mid_idx = (i + step_size // 2) % len(bnd)
                    p1 = bnd[mid_idx]

                    all_strokes.append({
                        "name": f"{node_name}_segment_{i}",
                        "node": node_name,
                        "category": node.category,
                        "p0": (float(p0[0] + ox), float(p0[1] + oy)),
                        "p1": (float(p1[0] + ox), float(p1[1] + oy)),
                        "p2": (float(p2[0] + ox), float(p2[1] + oy)),
                        "steps": 20,
                        "duration": 0.08
                    })

            for s in node.strokes:
                s_copy = dict(s)
                if "p0" in s_copy:
                    s_copy["p0"] = gt.apply(s_copy["p0"])
                    s_copy["p0"] = (s_copy["p0"][0] + ox, s_copy["p0"][1] + oy)
                if "p1" in s_copy:
                    s_copy["p1"] = gt.apply(s_copy["p1"])
                    s_copy["p1"] = (s_copy["p1"][0] + ox, s_copy["p1"][1] + oy)
                if "p2" in s_copy:
                    s_copy["p2"] = gt.apply(s_copy["p2"])
                    s_copy["p2"] = (s_copy["p2"][0] + ox, s_copy["p2"][1] + oy)
                s_copy["node"] = node_name
                all_strokes.append(s_copy)

        return all_strokes


def create_cat_with_accessories_rig(
    center: Tuple[float, float] = (400.0, 300.0),
    torso_width: float = 160.0,
    torso_height: float = 220.0
) -> KinematicAnchorTree:
    """
    Factory helper that creates a kinematic character rig (e.g. Cat / Pet) with:
      1. Torso Hull (elliptical closed polygon).
      2. Head Hull docked to torso neck socket.
      3. Collar Accessory snapped via coincident boundary subsegment to the neck (0.0px gap).
      4. Golden Bell Accessory docked to collar's bottom socket (0.0px gap).
    """
    rig = KinematicAnchorTree(name="character_root")
    cx, cy = center

    angles = np.linspace(0, 2 * math.pi, 60, endpoint=False)
    torso_rx, torso_ry = torso_width / 2.0, torso_height / 2.0
    torso_pts = np.column_stack([torso_rx * np.cos(angles), torso_ry * np.sin(angles)])

    torso = KinematicNode(
        name="torso",
        local_transform=SE2Transform(x=cx, y=cy + 40.0, theta=0.0),
        boundary_points=torso_pts,
        category="hull"
    )
    rig.add_node(torso)
    torso.add_docking_socket(name="neck_socket", arc_length_u=0.75, tag="head_mount")

    head_r = torso_rx * 0.75
    head_angles = np.linspace(0, 2 * math.pi, 48, endpoint=False)
    head_pts = np.column_stack([head_r * np.cos(head_angles), head_r * np.sin(head_angles)])

    head = KinematicNode(
        name="head",
        local_transform=SE2Transform(x=0.0, y=-torso_ry - head_r * 0.7, theta=0.0),
        boundary_points=head_pts,
        category="hull"
    )
    rig.add_node(head, parent_name="torso")

    collar = KinematicNode(name="collar", category="accessory")
    rig.add_node(collar, parent_name="head")
    rig.attach_coincident_subsegment(
        child_name="collar",
        parent_name="head",
        u_start=0.15,
        u_end=0.35,
        depth=14.0,
        num_samples=40,
        create_socket="bell_socket"
    )

    bell_r = 10.0
    bell_angles = np.linspace(0, 2 * math.pi, 24, endpoint=False)
    bell_pts = np.column_stack([bell_r * np.cos(bell_angles), bell_r * np.sin(bell_angles)])
    bell = KinematicNode(
        name="bell",
        boundary_points=bell_pts,
        category="accessory"
    )
    rig.add_node(bell, parent_name="collar")
    rig.attach_at_socket(
        child_name="bell",
        parent_name="collar",
        socket_name="bell_socket",
        align_normal=True,
        normal_offset=0.0
    )

    return rig
