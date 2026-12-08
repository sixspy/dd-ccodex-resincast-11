const QaDesk = {
  props: ['items', 'strips'],
  template: `
    <div class="rc-card"><h2>硬度样</h2>
      <table class="rc-table"><thead>
        <tr><th>样号</th><th>工单</th><th>正式硬度</th><th>结果</th></tr>
      </thead>
      <tbody><tr v-for="s in items" :key="s.id">
        <td>{{ s.sample_code }}</td>
        <td>{{ s.job_code }}</td>
        <td>{{ s.shored_hb === null || s.shored_hb === undefined ? '空白' : s.shored_hb }}</td>
        <td>{{ s.result === '待检' ? '未回样' : s.result }}</td>
      </tr></tbody></table>
    </div>
    <div class="rc-card" v-if="strips && strips.length"><h2>演算纸 · 影子预填</h2>
      <table class="rc-table"><thead>
        <tr><th>样号</th><th>工单</th><th>预写值</th><th>状态</th></tr>
      </thead>
      <tbody><tr v-for="p in strips" :key="p.id">
        <td>{{ p.sample_code }}</td>
        <td>{{ p.job_code }}</td>
        <td>{{ p.shored_hb }}</td>
        <td>{{ p.status === '影子' ? '未盖章 · 待升正（不计合格）' : '已升正' }}</td>
      </tr></tbody></table>
    </div>
  `,
};
