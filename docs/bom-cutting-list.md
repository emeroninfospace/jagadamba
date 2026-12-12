# BOM cutting list

Fabrication BOMs follow the drawing cutting list: one line per part, with its size and pieces, and ERPNext works out the quantity.

It applies to BOMs whose **Type** has **BOM Cutting List** ticked (migrating ticks it once on Trailers). Other BOMs show no Cutting Details and keep typed quantities. BOM has no Vehicle Type field; the finished item is the BOM's Item.

## Structure

- **Finished trailer** (e.g. `JGES-10504001` 21M Car Carrier): BOM whose lines are the sub-assemblies.
- **One sub-assembly item per drawing** (Item Group `(SFG-TR-CC) …`, Type Trailers, so it gets an automatic `205040xxxx` code), each with its own BOM. Set **Drawing** on that BOM; **Drawing No.** is filled from it.
- Sub-assembly BOM lines are raw materials (Kg) and bought-out items (Nos, Set, Pair).

## Line fields (Cutting Details)

| Field | Use |
| --- | --- |
| Part | Part name from the drawing |
| Pieces | Number of pieces |
| Length / Width / Thickness (mm) | Cut size. Width and Thickness for plates and sheets only; blank Thickness uses the Item's **Size T** |
| Unit Weight (kg) | Per piece, worked out; type it only when there are no dimensions |

- Plate or sheet (length, width, thickness): Unit Weight = L × W × T × 7.85 / 1,000,000.
- Section, pipe or bar (length only): Unit Weight = length / 1000 × the Item's **Unit Weight (kg/m)**.
- Qty = Pieces × Unit Weight for weight UOMs (Kg, Tonne), or Pieces for count UOMs.
- The same rules run on save. **Total Weight (kg)** on the BOM adds up the weight lines.

Keep each section Item's **Unit Weight (kg/m)** correct (e.g. JIS channel 150×75×6.5 = 18.6, 150×75×9 = 24.0): every BOM line of that Item uses it.

## Material Request from BOM

**Create > Material Request** on a BOM requests its exploded raw materials: every item from every sub-assembly level, once, with the total quantity in stock UOM.
