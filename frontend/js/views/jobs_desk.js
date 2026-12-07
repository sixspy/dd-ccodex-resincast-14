const JobsDesk = {
  props: ['items'],
  template: `
    <div class="rc-card"><h2>浇注工单</h2>
      <table class="rc-table"><thead><tr><th>工单号</th><th>模具</th><th>配方</th><th>状态</th></tr></thead>
      <tbody><tr v-for="j in items" :key="j.id"><td>{{ j.job_code }}</td><td>{{ j.mold_code }}</td><td>{{ j.recipe_code }}</td><td>{{ j.status }}</td></tr></tbody></table></div>`
};
