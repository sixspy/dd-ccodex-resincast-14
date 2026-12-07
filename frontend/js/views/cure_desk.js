const CureDesk = {
  props: ['items'],
  template: `
    <div class="rc-card"><h2>固化房位</h2>
      <table class="rc-table"><thead><tr><th>房位</th><th>区域</th><th>探头</th><th>状态</th></tr></thead>
      <tbody><tr v-for="b in items" :key="b.id"><td>{{ b.bay_code }}</td><td>{{ b.zone }}</td><td>{{ b.probe_ok ? '正常' : '断线' }}</td><td>{{ b.status }}</td></tr></tbody></table></div>`
};
