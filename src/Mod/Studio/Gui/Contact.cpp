// SPDX-License-Identifier: LGPL-2.1-or-later

#include "Contact.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <limits>
#include <map>
#include <memory>
#include <numeric>
#include <vector>

#include <BRepBndLib.hxx>
#include <BRepBuilderAPI_Copy.hxx>
#include <BRepMesh_IncrementalMesh.hxx>
#include <BRep_Tool.hxx>
#include <Bnd_Box.hxx>
#include <Poly_Triangulation.hxx>
#include <TopExp_Explorer.hxx>
#include <TopLoc_Location.hxx>
#include <TopoDS.hxx>
#include <TopoDS_Face.hxx>
#include <TopoDS_Shape.hxx>
#include <gp_Pnt.hxx>
#include <gp_Trsf.hxx>

#include <Base/Matrix.h>
#include <Base/Placement.h>
#include <Base/Vector3D.h>

namespace
{

using Vec = Base::Vector3d;

constexpr double shrinkBy = 0.05;  // mm: what an overlap must pass to count
constexpr double finest = 0.002;   // mm: the closest a facet's chord may come to its face (tiny parts)
constexpr double coarsest = 0.02;  // mm: well under the shrink, for big parts
constexpr int leafSize = 8;        // triangles in a leaf of the box tree

struct Box
{
    Vec lo {std::numeric_limits<double>::max(), std::numeric_limits<double>::max(), std::numeric_limits<double>::max()};
    Vec hi {
        std::numeric_limits<double>::lowest(),
        std::numeric_limits<double>::lowest(),
        std::numeric_limits<double>::lowest()
    };

    void add(const Vec& p)
    {
        lo.x = std::min(lo.x, p.x);
        lo.y = std::min(lo.y, p.y);
        lo.z = std::min(lo.z, p.z);
        hi.x = std::max(hi.x, p.x);
        hi.y = std::max(hi.y, p.y);
        hi.z = std::max(hi.z, p.z);
    }

    void add(const Box& other)
    {
        add(other.lo);
        add(other.hi);
    }

    bool meets(const Box& other) const
    {
        return lo.x <= other.hi.x && other.lo.x <= hi.x && lo.y <= other.hi.y && other.lo.y <= hi.y
            && lo.z <= other.hi.z && other.lo.z <= hi.z;
    }
};

using Triangle = std::array<Vec, 3>;

Box boxOf(const Triangle& t)
{
    Box box;
    for (const auto& p : t) {
        box.add(p);
    }
    return box;
}

struct Mesh
{
    struct Node
    {
        Box box;
        int left = -1;  // children, or -1 in a leaf
        int right = -1;
        int first = 0;  // a leaf's triangles: order[first, first + count)
        int count = 0;
    };

    std::vector<Triangle> triangles;
    std::vector<int> order;
    std::vector<Node> nodes;
};

int build(Mesh& mesh, const std::vector<Box>& boxes, const std::vector<Vec>& middles, int first, int count)
{
    Mesh::Node node;
    for (int i = first; i < first + count; ++i) {
        node.box.add(boxes[mesh.order[i]]);
    }
    node.first = first;
    node.count = count;
    int index = static_cast<int>(mesh.nodes.size());
    mesh.nodes.push_back(node);
    if (count <= leafSize) {
        return index;
    }
    Vec size = node.box.hi - node.box.lo;
    int axis = size.x >= size.y && size.x >= size.z ? 0 : (size.y >= size.z ? 1 : 2);
    auto along = [&](int i) {
        const Vec& m = middles[i];
        return axis == 0 ? m.x : (axis == 1 ? m.y : m.z);
    };
    int half = count / 2;
    auto begin = mesh.order.begin() + first;
    std::nth_element(begin, begin + half, begin + count, [&](int a, int b) { return along(a) < along(b); });
    int left = build(mesh, boxes, middles, first, half);
    int right = build(mesh, boxes, middles, first + half, count - half);
    mesh.nodes[index].left = left;
    mesh.nodes[index].right = right;
    return index;
}

/// `shape` meshed (a copy: the view's own mesh of it stays as it is); `shrunk`: each face's nodes moved inward along
/// the face's normal there by `shrinkBy`.
std::shared_ptr<Mesh> meshOf(const TopoDS_Shape& shape, bool shrunk)
{
    auto mesh = std::make_shared<Mesh>();
    if (shape.IsNull()) {
        return mesh;
    }
    TopoDS_Shape copy = BRepBuilderAPI_Copy(shape, Standard_True, Standard_False).Shape();
    Bnd_Box bounds;
    BRepBndLib::Add(copy, bounds);
    double across = bounds.IsVoid() ? 1.0 : std::sqrt(bounds.SquareExtent());
    double deflection = std::clamp(across * 1e-3, finest, coarsest);
    BRepMesh_IncrementalMesh(copy, deflection, Standard_False, 0.35, Standard_True);

    for (TopExp_Explorer it(copy, TopAbs_FACE); it.More(); it.Next()) {
        const TopoDS_Face& face = TopoDS::Face(it.Current());
        TopLoc_Location location;
        Handle(Poly_Triangulation) triangulation = BRep_Tool::Triangulation(face, location);
        if (triangulation.IsNull()) {
            continue;
        }
        const gp_Trsf where = location.Transformation();
        const bool reversed = face.Orientation() == TopAbs_REVERSED;
        const int count = triangulation->NbNodes();
        std::vector<Vec> nodes(count + 1);
        std::vector<Vec> normals(count + 1, Vec(0, 0, 0));
        for (int i = 1; i <= count; ++i) {
            gp_Pnt p = triangulation->Node(i).Transformed(where);
            nodes[i] = Vec(p.X(), p.Y(), p.Z());
        }
        std::vector<std::array<int, 3>> corners;
        corners.reserve(triangulation->NbTriangles());
        for (int t = 1; t <= triangulation->NbTriangles(); ++t) {
            int a = 0;
            int b = 0;
            int c = 0;
            triangulation->Triangle(t).Get(a, b, c);
            if (reversed) {
                std::swap(b, c);  // wound so its normal points out of the solid
            }
            corners.push_back({a, b, c});
            Vec normal = (nodes[b] - nodes[a]) % (nodes[c] - nodes[a]);  // out, as long as twice its area
            normals[a] += normal;
            normals[b] += normal;
            normals[c] += normal;
        }
        if (shrunk) {
            for (int i = 1; i <= count; ++i) {
                double length = normals[i].Length();
                if (length > 0.0) {
                    nodes[i] -= normals[i] * (shrinkBy / length);
                }
            }
        }
        for (const auto& c : corners) {
            mesh->triangles.push_back({nodes[c[0]], nodes[c[1]], nodes[c[2]]});
        }
    }

    const int total = static_cast<int>(mesh->triangles.size());
    if (total == 0) {
        return mesh;
    }
    std::vector<Box> boxes;
    std::vector<Vec> middles;
    boxes.reserve(total);
    middles.reserve(total);
    for (const auto& t : mesh->triangles) {
        boxes.push_back(boxOf(t));
        middles.push_back((t[0] + t[1] + t[2]) / 3.0);
    }
    mesh->order.resize(total);
    std::iota(mesh->order.begin(), mesh->order.end(), 0);
    mesh->nodes.reserve(2 * total / leafSize + 2);
    build(*mesh, boxes, middles, 0, total);
    return mesh;
}

/// Where a triangle crosses the line both planes share, as an interval along it: `p` the corners' places along it,
/// `d` their distances from the other triangle's plane (not all on one side). False if all three lie in that plane.
bool interval(const double p[3], const double d[3], double& lo, double& hi)
{
    int lone = 0;  // the corner on its own side
    if (d[0] * d[1] > 0.0) {
        lone = 2;
    }
    else if (d[0] * d[2] > 0.0) {
        lone = 1;
    }
    else if (d[1] * d[2] > 0.0 || d[0] != 0.0) {
        lone = 0;
    }
    else if (d[1] != 0.0) {
        lone = 1;
    }
    else if (d[2] != 0.0) {
        lone = 2;
    }
    else {
        return false;
    }
    const int a = (lone + 1) % 3;
    const int b = (lone + 2) % 3;
    const double ta = d[lone] == d[a] ? p[a] : p[lone] + (p[a] - p[lone]) * d[lone] / (d[lone] - d[a]);
    const double tb = d[lone] == d[b] ? p[b] : p[lone] + (p[b] - p[lone]) * d[lone] / (d[lone] - d[b]);
    lo = std::min(ta, tb);
    hi = std::max(ta, tb);
    return true;
}

/// Whether two triangles cross (Möller's interval test). Triangles in one plane only touch: they don't.
bool cross(const Triangle& t, const Triangle& u)
{
    const Vec nu = (u[1] - u[0]) % (u[2] - u[0]);
    const double lengthU = nu.Length();
    if (lengthU == 0.0) {
        return false;
    }
    double dt[3];
    for (int i = 0; i < 3; ++i) {
        dt[i] = nu * (t[i] - u[0]);
        if (std::abs(dt[i]) < 1e-9 * lengthU) {
            dt[i] = 0.0;
        }
    }
    if ((dt[0] > 0.0 && dt[1] > 0.0 && dt[2] > 0.0) || (dt[0] < 0.0 && dt[1] < 0.0 && dt[2] < 0.0)) {
        return false;
    }
    const Vec nt = (t[1] - t[0]) % (t[2] - t[0]);
    const double lengthT = nt.Length();
    if (lengthT == 0.0) {
        return false;
    }
    double du[3];
    for (int i = 0; i < 3; ++i) {
        du[i] = nt * (u[i] - t[0]);
        if (std::abs(du[i]) < 1e-9 * lengthT) {
            du[i] = 0.0;
        }
    }
    if ((du[0] > 0.0 && du[1] > 0.0 && du[2] > 0.0) || (du[0] < 0.0 && du[1] < 0.0 && du[2] < 0.0)) {
        return false;
    }
    const Vec line = nt % nu;
    const double ax = std::abs(line.x);
    const double ay = std::abs(line.y);
    const double az = std::abs(line.z);
    auto along = [&](const Vec& v) { return ax >= ay && ax >= az ? v.x : (ay >= az ? v.y : v.z); };
    const double pt[3] = {along(t[0]), along(t[1]), along(t[2])};
    const double pu[3] = {along(u[0]), along(u[1]), along(u[2])};
    double lo1 = 0.0;
    double hi1 = 0.0;
    double lo2 = 0.0;
    double hi2 = 0.0;
    if (!interval(pt, dt, lo1, hi1) || !interval(pu, du, lo2, hi2)) {
        return false;
    }
    return lo1 < hi2 && lo2 < hi1;
}

Box placedBox(const Box& box, const Base::Matrix4D& where)
{
    Box placed;
    for (double x : {box.lo.x, box.hi.x}) {
        for (double y : {box.lo.y, box.hi.y}) {
            for (double z : {box.lo.z, box.hi.z}) {
                placed.add(where * Vec(x, y, z));
            }
        }
    }
    return placed;
}

double volumeOf(const Box& box)
{
    Vec size = box.hi - box.lo;
    return size.x * size.y * size.z;
}

/// Whether a triangle of `a` (at `aToB`, in `b`'s frame) crosses one of `b`'s: both box trees walked together, so a
/// branch of either far from the other is passed over whole.
bool anyCross(const Mesh& a, const Base::Matrix4D& aToB, const Mesh& b)
{
    if (a.nodes.empty() || b.nodes.empty()) {
        return false;
    }
    thread_local std::vector<Box> placed;  // kept from call to call: no new memory each time
    thread_local std::vector<char> known;
    thread_local std::vector<std::pair<int, int>> stack;
    placed.resize(a.nodes.size());
    known.assign(a.nodes.size(), 0);
    auto placedNode = [&](int i) -> const Box& {
        if (!known[i]) {
            placed[i] = placedBox(a.nodes[i].box, aToB);
            known[i] = 1;
        }
        return placed[i];
    };
    stack.assign(1, {0, 0});
    while (!stack.empty()) {
        const auto [ia, ib] = stack.back();
        stack.pop_back();
        const Mesh::Node& na = a.nodes[ia];
        const Mesh::Node& nb = b.nodes[ib];
        const Box& boxA = placedNode(ia);
        if (!boxA.meets(nb.box)) {
            continue;
        }
        const bool leafA = na.left < 0;
        const bool leafB = nb.left < 0;
        if (leafA && leafB) {
            for (int i = na.first; i < na.first + na.count; ++i) {
                const Triangle& source = a.triangles[a.order[i]];
                Triangle t;
                for (int k = 0; k < 3; ++k) {
                    t[k] = aToB * source[k];
                }
                const Box box = boxOf(t);
                if (!box.meets(nb.box)) {
                    continue;
                }
                for (int j = nb.first; j < nb.first + nb.count; ++j) {
                    const Triangle& u = b.triangles[b.order[j]];
                    if (boxOf(u).meets(box) && cross(t, u)) {
                        return true;
                    }
                }
            }
            continue;
        }
        if (!leafA && (leafB || volumeOf(boxA) >= volumeOf(nb.box))) {
            stack.emplace_back(na.left, ib);
            stack.emplace_back(na.right, ib);
        }
        else {
            stack.emplace_back(ia, nb.left);
            stack.emplace_back(ia, nb.right);
        }
    }
    return false;
}

std::map<std::string, std::shared_ptr<Mesh>>& kept()
{
    static std::map<std::string, std::shared_ptr<Mesh>> meshes;
    return meshes;
}

std::shared_ptr<Mesh> keptMesh(const std::string& key, const TopoDS_Shape& shape, bool shrunk)
{
    auto& meshes = kept();
    const std::string name = key + (shrunk ? "#shrunk" : "#as made");
    auto found = meshes.find(name);
    if (found != meshes.end()) {
        return found->second;
    }
    if (meshes.size() > 256) {  // shapes changed since: start again
        meshes.clear();
    }
    auto mesh = meshOf(shape, shrunk);
    meshes[name] = mesh;
    return mesh;
}

}  // namespace

namespace StudioGui
{

bool contactHit(
    const std::string& keyA,
    const TopoDS_Shape& shapeA,
    const Base::Placement& placementA,
    const std::string& keyB,
    const TopoDS_Shape& shapeB,
    const Base::Placement& placementB
)
{
    auto a = keptMesh(keyA, shapeA, true);
    auto b = keptMesh(keyB, shapeB, false);
    const Base::Matrix4D aToB = (placementB.inverse() * placementA).toMatrix();
    return anyCross(*a, aToB, *b);
}

void contactForget()
{
    kept().clear();
}

}  // namespace StudioGui
