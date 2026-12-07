const HandbookPanel = {
  props: ['sections'],
  template: `<div><div class="rc-card" v-for="s in sections" :key="s.id"><h3>{{ s.title }}</h3><p>{{ s.body }}</p></div></div>`
};
