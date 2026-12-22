<template>
  <div class="about">
    <v-card class="ma-2 mb-3 pa-4 candor-about-card">
      <v-layout
        row
        wrap
        align-center
      >
        <v-flex
          xs12
          class="text-xs-center text-sm-left"
        >
          <span class="candor-about-logo-wrap mb-3">
            <img
              src="/Logo.png"
              alt="Candor Solution"
              class="candor-about-logo"
            >
          </span>
          <h2 class="headline font-weight-bold candor-about-title mb-2">
            Candor Solution Alerta Monitoring Platform
          </h2>
          <p class="body-1 candor-about-desc mb-3">
            Custom Network Operations Center (NOC) alert &amp; incident management solution powered by Alerta and Candor Solution.
          </p>
          <v-layout
            row
            wrap
            align-center
            class="candor-about-meta"
          >
            <v-chip
              small
              color="#0F1E36"
              text-color="white"
              class="mr-3 mb-2 font-weight-medium"
            >
              Candor Build v1.4.2 (Production)
            </v-chip>
            <span class="body-2 mb-2">
              Support:
              <a
                href="mailto:noc@candorsolution.com"
                class="candor-about-link"
              >noc@candorsolution.com</a>
            </span>
          </v-layout>
        </v-flex>
      </v-layout>
    </v-card>

    <manifest />
    <status />
  </div>
</template>

<script lang="ts">
import { Component, Vue } from 'vue-property-decorator'
import Manifest from '@/components/Manifest.vue'
import Status from '@/components/Status.vue'

@Component({
  components: {
    Manifest,
    Status
  }
})
export default class About extends Vue {}
</script>

<style scoped>
.candor-about-card {
  border-top: 4px solid #0284C7;
  border-radius: 8px;
}

.candor-about-logo-wrap {
  display: inline-block;
  background-color: #FFFFFF;
  border-radius: 6px;
  padding: 6px 12px;
  border: 1px solid #E2E8F0;
}

.candor-about-logo {
  max-height: 48px;
  max-width: 220px;
  width: auto;
  display: block;
  object-fit: contain;
}

.candor-about-title {
  color: #0F1E36;
  font-family: 'Segoe UI', Roboto, sans-serif;
}

.theme--dark .candor-about-title {
  color: #F8FAFC;
}

.candor-about-desc {
  color: #475569;
  max-width: 780px;
}

.theme--dark .candor-about-desc {
  color: #CBD5E1;
}

.candor-about-link {
  color: #0284C7;
  text-decoration: none;
  font-weight: 500;
}

.candor-about-link:hover {
  text-decoration: underline;
}
</style>
