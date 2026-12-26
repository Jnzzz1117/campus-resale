document.querySelectorAll("[data-selling-form]").forEach((form) => {
  form.addEventListener("submit", (event) => {
    if (form.dataset.running === "1") {
      event.preventDefault();
      return;
    }
    form.dataset.running = "1";
    form.querySelector("[data-selling-feedback]").textContent = "正在本机整理商品并查询成交记录，请稍等…";
  });
});
window.addEventListener("pageshow", () => {
  document.querySelectorAll("[data-selling-form]").forEach((form) => {
    delete form.dataset.running;
    form.querySelector("[data-selling-feedback]").textContent = "";
  });
});
