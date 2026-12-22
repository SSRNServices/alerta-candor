import Vue from 'vue'
import Vuetify from 'vuetify/lib'
import colors from 'vuetify/es5/util/colors'

import 'vuetify/src/stylus/app.styl'

Vue.use(Vuetify, {
  theme: {
    primary: '#1E3A8A',
    secondary: '#0284C7',
    accent: '#F59E0B'
  },
  iconfont: 'md'
})
