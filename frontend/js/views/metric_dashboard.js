const MetricDashboard = {
  props: ['tiles', 'busyBays', 'lowPails', 'qa'],
  emits: ['open-pour', 'open-claim'],
  template: `
    <section>
      <div class="rc-tiles">
        <div class="rc-tile" v-for="(n, label) in tiles" :key="label">
          <h3>{{ label }}</h3>
          <div class="num">{{ n }}</div>
        </div>
      </div>
      <div class="rc-card">
        <h3>硬度合格率</h3>
        <p v-if="qa && qa.denominator > 0">
          本班合格率 {{ pct }}%（{{ qa.qualified }}/{{ qa.denominator }}，仅计已盖合格章的样）
        </p>
        <p v-else>
          本班合格率 —（章未盖的预填不进分母，无可计样）
        </p>
      </div>
      <div class="rc-actions">
        <button class="rc-btn-primary" @click="$emit('open-pour')">开浇注</button>
        <button class="rc-btn-ghost" @click="$emit('open-claim')">占模具</button>
      </div>
      <div class="rc-card">
        <p>固化房占用：{{ busyBays }} 间 · 低余量料桶：{{ lowPails }} 桶</p>
      </div>
    </section>
  `,
  computed: {
    pct() {
      const q = this.qa || { qualified: 0, denominator: 0 };
      if (!q.denominator) return 0;
      return Math.round((100 * q.qualified) / q.denominator);
    },
  },
};
