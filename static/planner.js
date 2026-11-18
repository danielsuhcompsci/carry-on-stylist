const form = document.querySelector("#outfit-form");
const garment = document.querySelector("#garment");
const garmentName = document.querySelector("#garment-name");
const sampleUrl = garment.src;
const fileInput = form.elements.photo;
const plan = document.querySelector("#plan");
const result = document.querySelector("#result");
const submit = document.querySelector("#submit");
const error = document.querySelector("#error");
const categoryLabel = { bottom: "Bottom", shoes: "Shoes", layer: "Layer", top: "Top" };
let previewUrl;

fileInput?.addEventListener("change", () => {
  if (previewUrl) URL.revokeObjectURL(previewUrl);
  const file = fileInput.files[0];
  previewUrl = file ? URL.createObjectURL(file) : null;
  garment.src = previewUrl || sampleUrl;
  garment.alt = file ? "Selected garment" : "Pale blue striped Oxford shirt folded on oatmeal linen";
  garmentName.textContent = file?.name || "Blue Oxford shirt";
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  submit.disabled = true;
  error.hidden = true;
  try {
    const data = new FormData(form);
    const selected = form.querySelector("input:checked").closest("label");
    if (!fileInput?.files.length) {
      const sample = await fetch(sampleUrl);
      if (!sample.ok) throw new Error("The sample photo could not be loaded.");
      data.set("photo", await sample.blob(), "oxford.jpg");
    }
    const response = await fetch("/api/outfits", { method: "POST", body: data });
    const outfit = await response.json();
    if (!response.ok) throw new Error(outfit.error || "Please try again.");

    document.querySelector("#setting").textContent = selected.querySelector("span").textContent + " · " + selected.querySelector("small").textContent;
    document.querySelector("#advice").textContent = outfit.styling_note ?? outfit.suggestion;
    const list = document.querySelector("#pieces");
    list.replaceChildren();
    const rows = outfit.outfit_items ?? outfit.catalog_matches;
    for (const item of rows) {
      const row = document.createElement("li");
      const category = document.createElement("span");
      category.className = "item-type";
      category.textContent = categoryLabel[item.category] || item.category;
      const name = document.createElement("strong");
      name.textContent = item.piece;
      const id = document.createElement("span");
      id.className = "item-id";
      id.textContent = item.id;
      row.append(category, name, id);
      list.append(row);
    }
    document.querySelector("#result-title").textContent = outfit.mode === "demo" ? "Your packing list." : "Wardrobe matches.";
    plan.hidden = true;
    result.hidden = false;
    document.querySelector("#result-title").focus();
  } catch (failure) {
    error.textContent = failure.message || "The outfit could not be loaded.";
    error.hidden = false;
  } finally {
    submit.disabled = false;
  }
});
document.querySelector("#edit").addEventListener("click", () => {
  result.hidden = true;
  plan.hidden = false;
  form.querySelector("input:checked").focus();
});
