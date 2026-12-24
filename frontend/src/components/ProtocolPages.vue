<script setup lang="ts">
import { ref, watch } from 'vue'
import { fetchProtocol, type ProtocolDetail } from '../api/protocols'

const props = defineProps<{ protocolId: number }>()

const protocol = ref<ProtocolDetail | null>(null)
const error = ref<string | null>(null)

watch(
  () => props.protocolId,
  async (id, _previous, onCleanup) => {
    const controller = new AbortController()
    onCleanup(() => controller.abort())
    protocol.value = null
    error.value = null
    try {
      protocol.value = await fetchProtocol(id, controller.signal)
    } catch (e) {
      if (controller.signal.aborted) return
      error.value = e instanceof Error ? e.message : String(e)
    }
  },
  { immediate: true },
)
</script>

<template>
  <section class="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
    <p v-if="error" role="alert" class="rounded-md bg-red-50 p-3 text-sm text-red-700">
      Can't load the protocol: {{ error }}
    </p>
    <p v-else-if="!protocol" role="status" class="text-sm text-slate-500">Loading…</p>
    <template v-else>
      <h2 class="mb-4 text-lg font-semibold wrap-anywhere text-slate-900">{{ protocol.title }}</h2>
      <article v-for="page in protocol.pages" :key="page.page_number" class="mb-6 last:mb-0">
        <h3 class="mb-2 text-sm font-semibold text-slate-500">Page {{ page.page_number }}</h3>
        <p
          v-if="page.text.trim()"
          class="rounded-md bg-slate-50 p-4 text-sm wrap-anywhere whitespace-pre-wrap text-slate-800"
        >{{ page.text }}</p>
        <p v-else class="text-sm text-slate-500 italic">No text on this page.</p>
      </article>
    </template>
  </section>
</template>
