<script setup lang="ts">
import { nextTick, ref, useTemplateRef } from 'vue'
import type { Extracted } from './api/drafts'
import DraftPanel from './components/DraftPanel.vue'
import HealthStatus from './components/HealthStatus.vue'
import ProtocolList from './components/ProtocolList.vue'
import ProtocolPages from './components/ProtocolPages.vue'
import ProtocolUpload from './components/ProtocolUpload.vue'

const list = useTemplateRef('list')
const selected = useTemplateRef('selected')
const selectedId = ref<number | null>(null)
const source = ref<Extracted | null>(null)

async function select(id: number): Promise<void> {
  selectedId.value = id
  source.value = null
  await nextTick()
  selected.value?.scrollIntoView({ block: 'start' })
}
</script>

<template>
  <main class="min-h-screen bg-slate-100 p-6">
    <div class="mx-auto max-w-7xl space-y-6">
      <h1 class="text-2xl font-bold text-slate-900">Protocol to Config</h1>
      <div class="grid items-start gap-6 lg:grid-cols-[24rem_minmax(0,1fr)]">
        <div class="space-y-6">
          <ProtocolUpload @uploaded="list?.showNewest()" />
          <HealthStatus />
        </div>
        <div class="space-y-6">
          <ProtocolList ref="list" :selected-id="selectedId" @select="select" />
        </div>
      </div>
      <div
        v-if="selectedId !== null"
        ref="selected"
        class="min-h-screen scroll-mt-6 grid items-start gap-6 lg:grid-cols-2"
      >
        <DraftPanel :key="selectedId" :protocol-id="selectedId" @source="source = $event" />
        <ProtocolPages :protocol-id="selectedId" :source="source" />
      </div>
    </div>
  </main>
</template>
