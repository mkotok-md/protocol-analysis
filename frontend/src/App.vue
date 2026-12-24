<script setup lang="ts">
import { ref, useTemplateRef } from 'vue'
import HealthStatus from './components/HealthStatus.vue'
import ProtocolList from './components/ProtocolList.vue'
import ProtocolPages from './components/ProtocolPages.vue'
import ProtocolUpload from './components/ProtocolUpload.vue'

const list = useTemplateRef('list')
const selectedId = ref<number | null>(null)
</script>

<template>
  <main class="min-h-screen bg-slate-100 p-6">
    <div class="mx-auto max-w-6xl space-y-6">
      <h1 class="text-2xl font-bold text-slate-900">Protocol to Config</h1>
      <div class="grid items-start gap-6 lg:grid-cols-[24rem_minmax(0,1fr)]">
        <div class="space-y-6">
          <ProtocolUpload @uploaded="list?.showNewest()" />
          <HealthStatus />
        </div>
        <div class="space-y-6">
          <ProtocolList ref="list" :selected-id="selectedId" @select="selectedId = $event" />
          <ProtocolPages v-if="selectedId !== null" :protocol-id="selectedId" />
        </div>
      </div>
    </div>
  </main>
</template>
