const InventoryDesk = {
  props: ['items'],
  template: `
    <div class="rc-card"><h2>树脂料桶</h2>
      <p class="rc-hint">料桶余量与合格章、硬度预填无关，本页余量保持不动。</p>
      <table class="rc-table"><thead><tr><th>桶号</th><th>配方</th><th>余量</th></tr></thead>
      <tbody><tr v-for="p in items" :key="p.id"><td>{{ p.pail_code }}</td><td>{{ p.recipe_code }}</td><td>{{ p.remain_kg }} kg</td></tr></tbody></table></div>`
};
