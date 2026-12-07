const InventoryDesk = {
  props: {
    items: { type: Array, default: () => [] },
    recon: { type: Object, default: () => ({ pens: [], shadows: [], lanes: [] }) },
  },
  methods: {
    // 料桶页对账唯一标签口径：只有 aligned / return_posted 的笔才能标「已回称入账」；
    // 影子差重条永远走影子分支，不得误标成已回称入账。
    reconLabel(row) {
      if (row && (row.status === 'aligned' || row.return_posted === true)) {
        return '同笔对齐·已回称入账';
      }
      if (row && (row.status === 'shadow' || row.return_posted === false)) {
        return '影子差重·待咬合（未回称入账）';
      }
      return (row && row.label) || '分笔流水·未对齐';
    },
    badgeClass(row) {
      if (row && (row.status === 'aligned' || row.return_posted === true)) {
        return 'rc-badge rc-badge-ok';
      }
      return 'rc-badge rc-badge-shadow';
    },
  },
  template: `
    <div>
      <div class="rc-card">
        <h2>料桶库存</h2>
        <table class="rc-table"><thead><tr><th>桶号</th><th>配方</th><th>余量</th></tr></thead>
          <tbody><tr v-for="p in items" :key="p.id"><td>{{ p.pail_code }}</td><td>{{ p.recipe_code }}</td><td>{{ p.remain_kg }} kg</td></tr></tbody>
        </table>
      </div>

      <div class="rc-card">
        <h2>同笔对账 · 已对齐正式笔（浇出扣桶 + 刮净回桶）</h2>
        <table class="rc-table" v-if="recon.pens && recon.pens.length">
          <thead><tr><th>同笔编号</th><th>工单</th><th>料桶</th><th>浇出 g</th><th>回称 g</th><th>净耗 g</th><th>对账状态</th></tr></thead>
          <tbody>
            <tr v-for="p in recon.pens" :key="'pen-' + p.id">
              <td>{{ p.pen_code }}</td><td>{{ p.job_code }}</td><td>{{ p.pail_code || '—' }}</td>
              <td>{{ p.pour_weight_g }}</td><td>{{ p.return_weight_g }}</td><td>{{ p.diff_g }}</td>
              <td><span :class="badgeClass(p)">{{ reconLabel(p) }}</span></td>
            </tr>
          </tbody>
        </table>
        <p v-else class="rc-muted">暂无已对齐同笔。</p>
      </div>

      <div class="rc-card rc-card-shadow">
        <h2>影子差重条（未咬合 · 不得计已回称入账）</h2>
        <table class="rc-table" v-if="recon.shadows && recon.shadows.length">
          <thead><tr><th>工单</th><th>浇出 g</th><th>回称 g</th><th>差额 g</th><th>原因</th><th>对账状态</th></tr></thead>
          <tbody>
            <tr v-for="s in recon.shadows" :key="'shadow-' + s.id">
              <td>{{ s.job_code }}</td><td>{{ s.pour_weight_g }}</td><td>{{ s.return_weight_g }}</td>
              <td>{{ s.diff_g }}</td><td class="rc-shadow-reason">{{ s.reason }}</td>
              <td><span :class="badgeClass(s)">{{ reconLabel(s) }}</span></td>
            </tr>
          </tbody>
        </table>
        <p v-else class="rc-muted">无挂账影子差重条。</p>
        <p class="rc-hint">影子差重只表示两数尚未同笔咬合；在原子升正前，正式浇出栏与回称栏都不单边改，料桶页不得把它标成「已回称入账」。</p>
      </div>
    </div>`
};
