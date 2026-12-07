const QaDesk = {
  props: ['items'],
  template: `
    <div class="rc-card"><h2>硬度样</h2>
      <table class="rc-table"><thead><tr><th>样号</th><th>工单</th><th>结果</th></tr></thead>
      <tbody><tr v-for="s in items" :key="s.id"><td>{{ s.sample_code }}</td><td>{{ s.job_code }}</td><td>{{ s.result }}</td></tr></tbody></table></div>`
};
