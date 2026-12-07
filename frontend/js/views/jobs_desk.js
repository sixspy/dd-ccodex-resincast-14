const JobsDesk = {
  props: ['items'],
  emits: ['open-pour', 'open-weigh', 'pair-yi'],
  methods: {
    weighText(w) {
      if (!w) return '无称重记录';
      if (w.aligned) return `同笔对齐 ${w.pen_code || ''}`;
      if (w.state === 'shadow') return '影子差重·待升正';
      if (w.state === 'split') return '分笔未齐·不算对齐';
      return '未同笔对齐';
    },
    weighClass(w) {
      if (!w) return 'rc-badge rc-badge-none';
      if (w.aligned) return 'rc-badge rc-badge-ok';
      if (w.state === 'shadow') return 'rc-badge rc-badge-shadow';
      return 'rc-badge rc-badge-bad';
    },
    canPair(w) {
      return !!(w && !w.aligned && w.can_pair);
    },
  },
  template: `
    <div class="rc-card">
      <div class="rc-card-head">
        <h2>浇注工单（浇出克数 / 余料回称须同笔对齐）</h2>
        <button class="rc-btn-primary rc-btn-sm" @click="$emit('open-weigh')">同笔称重</button>
      </div>
      <table class="rc-table">
        <thead><tr>
          <th>工单号</th><th>模具</th><th>配方</th><th>状态</th>
          <th>浇出 g</th><th>回称 g</th><th>同笔对账</th><th>操作</th>
        </tr></thead>
        <tbody>
          <tr v-for="j in items" :key="j.id">
            <td>{{ j.job_code }}</td>
            <td>{{ j.mold_code }}</td>
            <td>{{ j.recipe_code }}</td>
            <td>{{ j.status }}</td>
            <td>{{ j.pour_weight_g || 0 }}</td>
            <td>{{ j.return_weight_g || 0 }}</td>
            <td><span :class="weighClass(j.weigh)">{{ weighText(j.weigh) }}</span></td>
            <td>
              <button v-if="canPair(j.weigh)" class="rc-btn-ghost rc-btn-sm"
                @click="$emit('pair-yi', j.id)">咬合升正</button>
              <span v-else-if="j.weigh && j.weigh.aligned" class="rc-muted">已齐</span>
              <span v-else class="rc-muted">—</span>
            </td>
          </tr>
        </tbody>
      </table>
      <p class="rc-hint">口径：浇出克数与刮净余料回称必须在同一笔记账；分两笔落账、影子差重未升正，一律不计已浇完。</p>
    </div>`
};
