async function loadStatus() {
  const out = document.getElementById("statusOutput");
  try {
    const res = await fetch("/api/status");
    const data = await res.json();
    out.textContent = JSON.stringify(data, null, 2);
  } catch (err) {
    out.textContent = `Error: ${err.message}`;
  }
}

async function loadItems() {
  const list = document.getElementById("itemsList");
  const msg = document.getElementById("itemMsg");
  list.innerHTML = "";
  try {
    const res = await fetch("/api/items");
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    if (data.items.length === 0) {
      msg.textContent = "No records yet.";
      return;
    }
    msg.textContent = `Loaded ${data.items.length} record(s).`;
    for (const item of data.items) {
      const li = document.createElement("li");
      li.textContent = `#${item.id}: ${item.name}`;
      list.appendChild(li);
    }
  } catch (err) {
    msg.textContent = `Failed to load items: ${err.message}`;
  }
}

document.getElementById("itemForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const input = document.getElementById("itemName");
  const msg = document.getElementById("itemMsg");
  try {
    const res = await fetch("/api/items", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name: input.value.trim() }),
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    input.value = "";
    msg.textContent = "Item saved.";
    await loadItems();
  } catch (err) {
    msg.textContent = `Failed to save item: ${err.message}`;
  }
});

document.getElementById("refreshStatusBtn").addEventListener("click", loadStatus);
loadStatus();
loadItems();
