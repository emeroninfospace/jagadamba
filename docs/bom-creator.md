# BOM Creator: start from a previous BOM

New BOM Creator → the **Multi-level BOM Creator** dialog has **Copy Materials From**:

- empty: an empty tree, as before;
- **Previous BOM**: the BOM's lines; a line with its own BOM (not Do Not Explode) becomes a
  sub-assembly with that BOM's materials under it, scaled from that BOM's quantity;
- **Previous BOM Creator**: its whole tree.

Picking the source fills Item Code, Quantity, Company and Currency from it. The Project is never
copied: set it in the dialog for the new BOMs. Change the Item Code
for a new product, and the Quantity to scale every material. **Create** opens the new BOM
Creator in the tree view: add, remove or change materials there, then **Submit** to create the
BOMs. A saved BOM Creator also has **Copy to New BOM Creator**.

Each copied row is placed under its parent item as the tree view shows it. Older BOM Creators can
hold a Parent Row No pointing at another assembly (ERPNext then leaves that row out of the BOMs
it creates); the copy corrects it.

Every BOM the BOM Creator makes is new (the previous BOMs are not changed), and ERPNext makes each
new BOM the Default BOM of its item.

## Sub-assembly lines on a BOM

Open a BOM line that has a **BOM No** (a sub-assembly): under **Sub-Assembly BOM** the row shows
that BOM's materials (Item Code and Description; a material that is itself a sub-assembly shows
its BOM) and its documents: files attached to that BOM, its Drawing and any drawing pointing at
that BOM, with the drawings' files. A drawing file limited to a role shows only to that role.
