document.documentElement.classList.add("js");
/* If the main script never arrived, show the stills instead of an empty story. */
addEventListener("load", () => {
  const page = document.documentElement;
  if (page.classList.contains("run")) return;
  page.classList.add("plain");
  document.querySelectorAll(".poster").forEach((i) => (i.src = i.dataset.src));
  document.getElementById("how")?.classList.remove("live");
});
