# Workflows

## Stand a block on the build plane

Pass each JSON array on this page to `Session.apply_ops` in an empty millimetre scene. For this block, rotate the stock around Z, then lift its bottom to Z = 0.

```json
[
  {"op": "create_box", "name": "stock", "size": [20, 10, 6]},
  {"op": "transform", "target": "stock", "rotate": [0, 0, 90], "move": [0, 0, 3]}
]
```

Check for 12 triangles, bounds `[[-5, -10, 0], [5, 10, 6]]` within float32 precision, volume 1200 mm³, and area 760 mm².

## Two-post stand: duplicate a part and group the assembly

```json
[
  {"op":"create_box", "name":"base", "size":[40,22,4]},
  {"op":"transform", "target":"base", "move":[0,0,2]},
  {"op":"create_cylinder", "name":"left", "radius":2, "height":16, "segments":16},
  {"op":"transform", "target":"left", "move":[-14,0,12]},
  {"op":"duplicate", "target":"left", "name":"right"},
  {"op":"transform", "target":"right", "move":[28,0,0]},
  {"op":"create_box", "name":"bar", "size":[36,6,4]},
  {"op":"transform", "target":"bar", "move":[0,0,22]},
  {"op":"group", "name":"stand", "members":["base","left","right","bar"]}
]
```

Expected: 4 closed mesh objects, 1 group, 152 triangles, overall bounds `[[-20,-11,0],[20,11,24]]` mm. The plates touch the posts; a group keeps the four meshes separate. `history("goto", 5)` shows the right post before its move. `history("goto", 9)` restores the assembly.

![Fixed-camera edge projection of the four objects in the stand group](images/m2-stand.png)

## Inspect and repair a damaged housing

Load a small mesh directly from indexed JSON. This example has a missing top triangle, a split seam, one reversed face, a duplicate face, a degenerate face and an unused vertex.

```json
[
  {"op":"create_mesh","name":"housing",
   "vertices":[[-1,-1.5,-2],[1,-1.5,-2],[1,1.5,-2],[-1,1.5,-2],[-1,-1.5,2],[1,-1.5,2],[1,1.5,2],[-1,1.5,2],[1,-1.5,2],[0,0,0]],
   "faces":[[0,3,2],[0,2,1],[4,6,7],[8,1,0],[0,5,4],[1,2,6],[1,6,5],[2,3,7],[2,7,6],[3,0,4],[3,4,7],[0,3,2],[0,0,1]]}
]
```

1. Call `session.inspect("housing", "full")`. Expect 13 triangles, boundary and face defects, and no reliable volume.
2. Call `session.repair("housing")`. Expect one weld, one unused vertex removed, one duplicate and one degenerate removed, one face flipped, and one new cap triangle. The repair is one undoable step.
3. Repeat full inspection. Expect 12 triangles, watertight topology, 24 mm³ and 52 mm², and no findings within the check limits.

The same sequence works as MCP tool calls. Render before and after repair, then call `export(path="housing.glb", target="housing")`. For an offline export, save the operation array, append `{"op":"repair","target":"housing"}`, and run `mini3d export ops.json housing.glb`.

![Fixed-camera projection of the housing before repair in red, and after repair in teal](images/m3-repair.png)

## Render a wheel stand

Apply the stand recipe above, then start a new feature batch. The wheel faces the front camera; the perspective view shows how it sits against the bar.

```json
[
  {"op":"create_torus","name":"rim","major_radius":6,"minor_radius":0.85,"segments":64,"sides":20},
  {"op":"transform","target":"rim","rotate":[90,0,0],"move":[0,-6,22]},
  {"op":"create_cylinder","name":"hub","radius":1.9,"height":8,"segments":32},
  {"op":"transform","target":"hub","rotate":[90,0,0],"move":[0,-4,22]},
  {"op":"create_box","name":"spoke_horizontal","size":[11.4,1.1,1.2]},
  {"op":"transform","target":"spoke_horizontal","move":[0,-6,22]},
  {"op":"create_box","name":"spoke_diagonal_a","size":[11.4,1.1,1.2]},
  {"op":"transform","target":"spoke_diagonal_a","rotate":[0,60,0],"move":[0,-6,22]},
  {"op":"create_box","name":"spoke_diagonal_b","size":[11.4,1.1,1.2]},
  {"op":"transform","target":"spoke_diagonal_b","rotate":[0,120,0],"move":[0,-6,22]},
  {"op":"group","name":"wheel","members":["rim","hub","spoke_horizontal","spoke_diagonal_a","spoke_diagonal_b"]}
]
```

1. Use `session.render()` to check all four views with one image. The wheel and stand are separate meshes; contacts and overlaps between objects are intentional in this fixture.
2. Use `session.render("front", focus="wheel", wireframe=True)` to check the rim and spokes. The report now covers the wheel group's source meshes.
3. Use `session.render("perspective", section={"normal":[1,0,0],"offset":0})` to retain the X ≤ 0 half, with the cut rim in amber. The report still describes the uncut assembly.

![Labeled front, right, top, and perspective views of the wheel stand](images/m4-contact-sheet.png)

## Mechanical bracket with two through-holes

Union overlapping stock, then subtract a drill at each mirrored position. The Boolean updates `target`; remove the separate tools when you are done with them. This recipe pins the built-in backend so it also runs in the NumPy-only install.

```json
[
  {"op":"create_box","name":"bracket","size":[48,30,6]},
  {"op":"transform","target":"bracket","move":[0,0,3]},
  {"op":"create_box","name":"upright","size":[48,6,24]},
  {"op":"transform","target":"upright","move":[0,12,15]},
  {"op":"boolean","target":"bracket","other":"upright","mode":"union","backend":"builtin"},
  {"op":"delete","target":"upright"},
  {"op":"create_cylinder","name":"drill","radius":3,"height":12,"segments":24},
  {"op":"transform","target":"drill","move":[12,-5,3]},
  {"op":"boolean","target":"bracket","other":"drill","mode":"subtract","backend":"builtin"},
  {"op":"mirror","target":"drill","normal":[1,0,0]},
  {"op":"boolean","target":"bracket","other":"drill","mode":"subtract","backend":"builtin"},
  {"op":"delete","target":"drill"}
]
```

Expected: one watertight shell, bounds `[[-24,-15,0],[24,15,27]]` mm and about 14,352.57 mm³ of material. Inspect the top view for both holes. The 24-sided drill removes the volume of a regular polygon prism, so the result differs slightly from the ideal cylinder calculation.

![Four rendered views of the bracket, showing the two mounting holes](images/m6-bracket.png)

## Repeating pattern around a pivot

Move the seed away from the Z axis, then make eight polar slots. A full sweep leaves out the duplicate at 360 degrees. For a linear run use `pattern="linear"` with a translation `step`; for a grid use `pattern="grid"` and set `count` and `step` to three-component arrays.

```json
[
  {"op":"create_box","name":"pattern","size":[3,2,4]},
  {"op":"transform","target":"pattern","move":[8,0,2]},
  {"op":"array","target":"pattern","pattern":"polar","count":8}
]
```

Expected: eight closed shells, 96 triangles and a summed volume of 192 mm³. Separate shells are intentional here.

![A polar array of eight blocks](images/m6-pattern.png)

## Revolve a hollow vase

The first profile coordinate is radius; the second is height. Trace the outside upward, then the cavity downward. The two points on the axis create a solid bottom, and the small inward step at the top forms the rim.

```json
[
  {"op":"create_polygon_profile","name":"vase_section","points":[[0,0],[7,0],[10,2],[12,9],[10,17],[7,24],[7,31],[9,32],[9,35],[6.5,35],[6.5,32],[5,31],[5,24],[8,17],[10,9],[8,3],[0,3]]},
  {"op":"revolve_profile","name":"vase","profile":"vase_section","segments":96}
]
```

Check for one watertight shell, a visible opening in the top view, and bounds `[[-12,-12,0],[12,12,35]]` mm. A render section across X=0 reveals the 3 mm bottom and the cavity. The operation creates the hollow shape from its profile; it does not rely on a mesh subtraction.

![Revolved vase in the four-view contact sheet](images/m7-vase.png)

## Extrude a mounting plate and loft a chamfered post

The plate's square holes are part of the sketch. Loft the two matching four-vertex post sections, then chamfer the resulting convex part. The angled arm is a separate sweep.

```json
[
  {"op":"create_polygon_profile","name":"plate_outline","points":[[-15,-10],[15,-10],[15,10],[-15,10]],"holes":[[[-12,-5],[-8,-5],[-8,-1],[-12,-1]],[[8,-5],[12,-5],[12,-1],[8,-1]]]},
  {"op":"extrude_profile","name":"plate","profile":"plate_outline","height":3},
  {"op":"create_polygon_profile","name":"post_base","points":[[-4,-2],[4,-2],[4,6],[-4,6]]},
  {"op":"create_polygon_profile","name":"post_top","points":[[-2,0],[2,0],[2,4],[-2,4]]},
  {"op":"loft","name":"post","sections":[{"profile":"post_base","z":3},{"profile":"post_top","z":15}]},
  {"op":"bevel","target":"post","width":0.35},
  {"op":"create_polygon_profile","name":"arm_section","points":[[-0.7,-0.7],[0.7,-0.7],[0.7,0.7],[-0.7,0.7]]},
  {"op":"sweep","name":"arm","profile":"arm_section","path":[[0,2,13],[6,2,13],[9,2,10],[9,2,4]]},
  {"op":"group","name":"mount","members":["plate","post","arm"]}
]
```

Inspect the plate alone: **1,704 mm³** and two through-holes. The three parts remain separate objects. Render `focus="mount"` to check their placement, or `focus="post"` to see the edge chamfers.

![Profile-built mounting plate, chamfered lofted post and swept arm](images/m7-mount.png)

## Refine a grooved collar and reduce its export size

Start with a coarse radial section. Two Loop levels round the lips of the groove; Taubin smoothing eases the remaining faceting. Collapse edges on this refined mesh to keep the bore and groove within a smaller triangle budget.

```json
[
  {"op":"create_polygon_profile","name":"section","points":[[5,0],[9.5,0],[11,0],[12,1],[12,2.5],[11,3.5],[9,3.5],[8.25,4.25],[8.25,6.75],[9,7.5],[11,7.5],[12,8.5],[12,10],[11,11],[9.5,11],[5,11],[4.5,10.5],[4.5,9],[4.5,2],[4.5,0.5]]},
  {"op":"revolve_profile","name":"collar","profile":"section","segments":24},
  {"op":"subdivide","target":"collar","levels":2},
  {"op":"smooth","target":"collar","method":"taubin","iterations":2,"strength":0.4},
  {"op":"simplify","target":"collar","target_faces":1600}
]
```

The turned source has 960 triangles. Check the subdivision warning: two levels produce 15,360. Smoothing keeps that count; simplification reduces the stored mesh, not just its render preview. Inspect the final collar at full level and check that the top view still shows the bore. Use `history("goto", 4)` to compare it with the dense shape before simplification.

![Labeled views of the simplified collar, showing the bore and the groove](images/m8-collar.png)

## Blend an organic creature with SDFs

Start with a rounded body, then blend a head, snout, paws, ears and tail. Smooth subtraction makes two shallow eye sockets. Keep the noise amplitude smaller than facial features. The field named `pup` keeps the recipe; `pup_mesh` holds the indexed surface.

```json
[
  {"op":"sdf_create","name":"pup","radius":2.6,"center":[0,0,3.1]},
  {"op":"sdf_create","name":"head","radius":1.7,"center":[2.1,0,4.4]},
  {"op":"sdf_combine","target":"pup","other":"head","k":0.9},
  {"op":"sdf_create","name":"snout","shape":"capsule","start":[2.7,0,4.25],"end":[3.9,0,4.02],"radius":0.88},
  {"op":"sdf_combine","target":"pup","other":"snout","k":0.56},
  {"op":"sdf_create","name":"paw_a","shape":"capsule","start":[-1.1,-1.1,0.64],"end":[-1.0,-1.0,2.25],"radius":0.64},
  {"op":"sdf_combine","target":"pup","other":"paw_a","k":0.7},
  {"op":"sdf_create","name":"paw_b","shape":"capsule","start":[-1.1,1.1,0.64],"end":[-1.0,1.0,2.25],"radius":0.64},
  {"op":"sdf_combine","target":"pup","other":"paw_b","k":0.7},
  {"op":"sdf_create","name":"paw_c","shape":"capsule","start":[1.45,-1.05,0.62],"end":[0.9,-0.95,2.25],"radius":0.62},
  {"op":"sdf_combine","target":"pup","other":"paw_c","k":0.66},
  {"op":"sdf_create","name":"paw_d","shape":"capsule","start":[1.45,1.05,0.62],"end":[0.9,0.95,2.25],"radius":0.62},
  {"op":"sdf_combine","target":"pup","other":"paw_d","k":0.66},
  {"op":"sdf_create","name":"ear_a","shape":"capsule","start":[1.9,-0.89,5.38],"end":[1.55,-1.28,6.88],"radius":0.48},
  {"op":"sdf_combine","target":"pup","other":"ear_a","k":0.55},
  {"op":"sdf_create","name":"ear_b","shape":"capsule","start":[1.9,0.89,5.38],"end":[1.55,1.28,6.88],"radius":0.48},
  {"op":"sdf_combine","target":"pup","other":"ear_b","k":0.55},
  {"op":"sdf_create","name":"tail","shape":"capsule","start":[-1.84,0,3.04],"end":[-3.95,0,4.36],"radius":0.55},
  {"op":"sdf_combine","target":"pup","other":"tail","k":0.64},
  {"op":"sdf_create","name":"eye_a","radius":0.43,"center":[3.12,-1.29,4.85]},
  {"op":"sdf_combine","target":"pup","other":"eye_a","mode":"subtract","k":0.18},
  {"op":"sdf_create","name":"eye_b","radius":0.43,"center":[3.12,1.29,4.85]},
  {"op":"sdf_combine","target":"pup","other":"eye_b","mode":"subtract","k":0.18},
  {"op":"sdf_domain","target":"pup","mode":"noise_displace","amount":0.035,"frequency":1.1,"seed":17},
  {"op":"sdf_to_mesh","field":"pup","name":"pup_mesh","resolution":[72,48,56],"chunk_size":16}
]
```

Render the contact sheet and inspect `pup_mesh` before export. A larger grid such as `[96,64,76]` adds triangles and improves small details; compare its silhouette and the measured volume against the first result. Only the mesh is included in GLB, OBJ, STL and PLY exports.

![Organically blended pup rendered from a chunked SDF mesh](images/m9-pup.png)

## Color and round-trip a control console

Give the housing, deck, dial, and two indicator buttons distinct materials. The object names and material factors go into the GLB along with the geometry.

```json
[
  {"op":"create_box","name":"housing","size":[42,28,8]},
  {"op":"bevel","target":"housing","width":1},
  {"op":"transform","target":"housing","move":[0,0,4]},
  {"op":"set_material","target":"housing","material":{"base_color":[0.035,0.075,0.15],"metallic":0.12,"roughness":0.6}},
  {"op":"create_box","name":"deck","size":[35,21,2]},
  {"op":"bevel","target":"deck","width":0.45},
  {"op":"transform","target":"deck","move":[0,0,9]},
  {"op":"set_material","target":"deck","material":{"base_color":[0.28,0.39,0.5],"metallic":0.72,"roughness":0.32}},
  {"op":"create_cylinder","name":"dial","radius":6.5,"height":5},
  {"op":"transform","target":"dial","move":[-7,0,12.5]},
  {"op":"set_material","target":"dial","material":{"base_color":[0.94,0.48,0.035],"metallic":0.2,"roughness":0.38}},
  {"op":"create_cylinder","name":"ready","radius":2.75,"height":2.5,"segments":24},
  {"op":"duplicate","target":"ready","name":"alert"},
  {"op":"transform","target":"ready","move":[8,-4.5,11.25]},
  {"op":"transform","target":"alert","move":[8,4.5,11.25]},
  {"op":"set_material","target":"ready","material":{"base_color":[0.045,0.68,0.36],"roughness":0.24}},
  {"op":"set_material","target":"alert","material":{"base_color":[0.85,0.06,0.055],"roughness":0.24}},
  {"op":"group","name":"console","members":["housing","deck","dial","ready","alert"]}
]
```

Export `console` to `console.glb`. In a fresh scene, import its named dial with `{"op":"import_mesh","path":"console.glb","node":"dial","name":"dial"}`. Inspect the dial to check its dimensions and color factors. Repeat for the other nodes to render the complete reimported assembly.

![Four views of a slate control console with a yellow dial and red and green indicator buttons](images/m10-console.png)

## Revolve a coffee mug with a solid handle

The section runs up the outside, over the rim, and back down the inside. It leaves a 6 mm floor on the axis. Extrude a C-shaped handle, rotate it into the XZ plane, and union its two ends into the wall. Pin the built-in Boolean so the recipe runs on the NumPy-only install.

```json
[
  {"op":"create_polygon_profile","name":"body_section","points":[[0,0],[29,0],[32,0.6],[34,3],[36,9],[39,70],[39,77],[38.5,79],[37,80],[35.8,79.8],[35,78.5],[35,74],[31.5,9],[30,6],[0,6]]},
  {"op":"revolve_profile","name":"mug","profile":"body_section","segments":32},
  {"op":"create_polygon_profile","name":"handle_outline","points":[[34,18],[47,15],[58,17],[66,22],[71,30],[73,41],[72,52],[68,61],[61,68],[51,71],[35.5,68],[35.3,61],[49.5,64],[57,62],[62,56],[65,49],[66,40],[63,31],[58,26],[50,23],[34.5,25]]},
  {"op":"extrude_profile","name":"handle","profile":"handle_outline","height":10},
  {"op":"transform","target":"handle","rotate":[90,0,0],"move":[0,5,0]},
  {"op":"boolean","target":"mug","other":"handle","mode":"union","backend":"builtin"},
  {"op":"delete","target":"handle"},
  {"op":"set_material","target":"mug","material":{"base_color":[0.07,0.49,0.46],"roughness":0.22}}
]
```

Inspect `mug` for one watertight shell with about **98,277 mm³** of material. In the top view the cavity is open; in the front view the handle has a clear opening. A section with `normal=[0,1,0]` and `offset=0` exposes the wall and base. Use `history("goto", 2)` to see the body before the handle, then go back to step 8 for the finished mug.

![Four views of a teal coffee mug, showing its upper opening and attached handle](images/m11-mug.png)

## Assemble a chair with tapered legs

Loft a square foot into a wider, offset square under the seat. Mirror that leg across X and Y to put the splay on all four corners. Two leaning lofts support the backrest. The timber frame and cushion use different materials, and every part stays individually selectable.

```json
[
  {"op":"create_box","name":"seat_frame","size":[440,420,32]},
  {"op":"bevel","target":"seat_frame","width":11},
  {"op":"transform","target":"seat_frame","move":[0,0,432]},
  {"op":"create_box","name":"cushion","size":[414,389,46]},
  {"op":"bevel","target":"cushion","width":16},
  {"op":"transform","target":"cushion","move":[0,-5,471]},
  {"op":"create_polygon_profile","name":"foot","points":[[-208,-196],[-174,-196],[-174,-162],[-208,-162]]},
  {"op":"create_polygon_profile","name":"leg_top","points":[[-190,-171],[-142,-171],[-142,-123],[-190,-123]]},
  {"op":"loft","name":"leg_fl","sections":[{"profile":"foot","z":0},{"profile":"leg_top","z":416}]},
  {"op":"duplicate","target":"leg_fl","name":"leg_fr"},
  {"op":"mirror","target":"leg_fr","normal":[1,0,0]},
  {"op":"duplicate","target":"leg_fl","name":"leg_rl"},
  {"op":"mirror","target":"leg_rl","normal":[0,1,0]},
  {"op":"duplicate","target":"leg_rl","name":"leg_rr"},
  {"op":"mirror","target":"leg_rr","normal":[1,0,0]},
  {"op":"create_polygon_profile","name":"upright_foot","points":[[-181,142],[-149,142],[-149,176],[-181,176]]},
  {"op":"create_polygon_profile","name":"upright_top","points":[[-176,211],[-154,211],[-154,241],[-176,241]]},
  {"op":"loft","name":"back_left","sections":[{"profile":"upright_foot","z":438},{"profile":"upright_top","z":861}]},
  {"op":"duplicate","target":"back_left","name":"back_right"},
  {"op":"mirror","target":"back_right","normal":[1,0,0]},
  {"op":"create_box","name":"backrest","size":[394,26,152]},
  {"op":"bevel","target":"backrest","width":10},
  {"op":"transform","target":"backrest","rotate":[-9,0,0],"move":[0,201,769]},
  {"op":"group","name":"timber","members":["seat_frame","leg_fl","leg_fr","leg_rl","leg_rr","back_left","back_right","backrest"]},
  {"op":"set_material","target":"timber","material":{"base_color":[0.32,0.155,0.07],"roughness":0.62}},
  {"op":"set_material","target":"cushion","material":{"base_color":[0.035,0.28,0.31],"roughness":0.8}},
  {"op":"group","name":"chair","members":["seat_frame","cushion","leg_fl","leg_fr","leg_rl","leg_rr","back_left","back_right","backrest"]}
]
```

The chair measures **440 × 451 × 861 mm** and exports as nine separately named, closed meshes. The feet start at Z = 0 and each leg meets the seat frame at Z = 416. The back supports overlap the rest as joinery. Inspection measures the members individually, and the reported assembly volume is their sum.

![Four views of a chair with tapered timber legs, a leaning backrest and a teal cushion](images/m11-chair.png)

## Extrude a twelve-tooth gear

Each row of five outline points is one 30° pitch, with root radius 22 mm and tip radius 28 mm. The hexagon is a through-bore with 16 mm across flats. Extrude the outline and bore together to get one closed solid with flat tooth flanks.

```json
[
  {"op":"create_polygon_profile","name":"wheel_outline","points":[
    [21.25037,-5.69402],[21.66577,-3.82026],[27.79129,-3.41234],[27.79129,3.41234],[21.66577,3.82026],
    [21.25037,5.69402],[20.67324,7.52444],[25.77414,10.94047],[22.36179,16.85082],[16.85298,14.14133],
    [15.55635,15.55635],[14.14133,16.85298],[16.85082,22.36179],[10.94047,25.77414],[7.52444,20.67324],
    [5.69402,21.25037],[3.82026,21.66577],[3.41234,27.79129],[-3.41234,27.79129],[-3.82026,21.66577],
    [-5.69402,21.25037],[-7.52444,20.67324],[-10.94047,25.77414],[-16.85082,22.36179],[-14.14133,16.85298],
    [-15.55635,15.55635],[-16.85298,14.14133],[-22.36179,16.85082],[-25.77414,10.94047],[-20.67324,7.52444],
    [-21.25037,5.69402],[-21.66577,3.82026],[-27.79129,3.41234],[-27.79129,-3.41234],[-21.66577,-3.82026],
    [-21.25037,-5.69402],[-20.67324,-7.52444],[-25.77414,-10.94047],[-22.36179,-16.85082],[-16.85298,-14.14133],
    [-15.55635,-15.55635],[-14.14133,-16.85298],[-16.85082,-22.36179],[-10.94047,-25.77414],[-7.52444,-20.67324],
    [-5.69402,-21.25037],[-3.82026,-21.66577],[-3.41234,-27.79129],[3.41234,-27.79129],[3.82026,-21.66577],
    [5.69402,-21.25037],[7.52444,-20.67324],[10.94047,-25.77414],[16.85082,-22.36179],[14.14133,-16.85298],
    [15.55635,-15.55635],[16.85298,-14.14133],[22.36179,-16.85082],[25.77414,-10.94047],[20.67324,-7.52444]
  ],"holes":[[[-8,-4.6188],[0,-9.2376],[8,-4.6188],[8,4.6188],[0,9.2376],[-8,4.6188]]]},
  {"op":"extrude_profile","name":"gear","profile":"wheel_outline","height":9},
  {"op":"set_material","target":"gear","material":{"base_color":[0.26,0.38,0.54],"metallic":0.78,"roughness":0.31}}
]
```

Expect **264 triangles**, a 9 mm thickness, and about **16,284.30 mm³** of material. The top view shows all twelve teeth and the open bore.

![Four views of a steel-blue twelve-tooth gear with a hexagonal bore](images/m11-gear.png)

## Build the final gallery

The mug, chair, gear, and [SDF creature](#blend-an-organic-creature-with-sdfs) use only the structured operations above. From the source checkout, generate their operation files, contact sheets, and GLBs with:

```sh
python -m benchmarks.m11 --output artifacts/m11/gallery
```

For a single recipe, copy its JSON array to a file in your workspace, then run `mini3d inspect <recipe>.json --level full`, `mini3d render <recipe>.json -o <recipe>.png`, and `mini3d export <recipe>.json <recipe>.glb`. The same array works in `apply_ops` over MCP. See the [installed measurements](M11_BASELINE.md) for timings and check coverage.
