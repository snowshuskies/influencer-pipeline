"""Small helpers shared by the steps."""
import numpy as np
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def bvh_of(obj):
    dg = bpy.context.evaluated_depsgraph_get()
    return BVHTree.FromObject(obj, dg)


def surface_from_front(bvh, x, z, y_start=-1.0):
    """Shoot a ray from in front of the face (camera side, -Y) and return the skin point and normal."""
    loc, nor, idx, dist = bvh.ray_cast(Vector((x, y_start, z)), Vector((0, 1, 0)))
    return loc, nor


def node(nt, kind, loc=(0, 0), **inputs):
    n = nt.nodes.new(kind)
    n.location = loc
    for k, val in inputs.items():
        n.inputs[k].default_value = val
    return n


def link(nt, a, b):
    nt.links.new(a, b)


def new_material(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    return m, m.node_tree
