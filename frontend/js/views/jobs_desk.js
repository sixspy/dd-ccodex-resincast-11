const JobsDesk = {
  props: ['items', 'samples', 'strips', 'stamps'],
  template: `
    <div class="rc-card"><h2>浇注工单</h2>
      <table class="rc-table"><thead>
        <tr><th>工单号</th><th>模具</th><th>配方</th><th>状态</th><th>硬度</th><th>合格章</th></tr>
      </thead>
      <tbody><tr v-for="j in items" :key="j.id">
        <td>{{ j.job_code }}</td>
        <td>{{ j.mold_code }}</td>
        <td>{{ j.recipe_code }}</td>
        <td>{{ j.status }}</td>
        <td>{{ hardnessCell(j) }}</td>
        <td>{{ stampCell(j) }}</td>
      </tr></tbody></table></div>
  `,
  methods: {
    sampleFor(j) {
      return (this.samples || []).find(s => s.job_id === j.id);
    },
    stripFor(j) {
      return (this.strips || []).find(s => s.job_id === j.id && s.status === '影子');
    },
    stampFor(j) {
      return (this.stamps || []).find(s => s.job_id === j.id);
    },
    hardnessCell(j) {
      const s = this.sampleFor(j);
      if (s && s.shored_hb !== null && s.shored_hb !== undefined) {
        return `${s.shored_hb} HB · ${s.result}`;
      }
      const strip = this.stripFor(j);
      if (strip) {
        return `空白（演算纸预写 ${strip.shored_hb}，非回样）`;
      }
      return '空白';
    },
    stampCell(j) {
      const st = this.stampFor(j);
      return st && st.hardness_stamp ? '已盖' : '未盖';
    },
  },
};
