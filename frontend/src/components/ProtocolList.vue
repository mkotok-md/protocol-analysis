<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { fetchProtocols, type Protocol, type ProtocolStatus } from '../api/protocols'

defineProps<{ selectedId: number | null }>()
const emit = defineEmits<{ select: [id: number] }>()

const PAGE_SIZE = 10
const POLL_MS = 2000

const STATUS: Record<ProtocolStatus, { label: string; badge: string }> = {
  uploaded: { label: 'Uploaded', badge: 'bg-slate-100 text-slate-700' },
  extracting: { label: 'Extracting text…', badge: 'bg-amber-100 text-amber-800' },
  extracted: { label: 'Text extracted', badge: 'bg-emerald-100 text-emerald-800' },
  failed: { label: 'Failed', badge: 'bg-red-100 text-red-800' },
}

const protocols = ref<Protocol[]>([])
const count = ref(0)
const offset = ref(0)
const loaded = ref(false)
const error = ref<string | null>(null)
let controller: AbortController | null = null
let timer: number | undefined

const lastShown = computed(() => offset.value + protocols.value.length)

async function load(newOffset = offset.value): Promise<void> {
  controller?.abort()
  window.clearTimeout(timer)
  const current = new AbortController()
  controller = current
  try {
    const list = await fetchProtocols(PAGE_SIZE, newOffset, current.signal)
    offset.value = newOffset
    protocols.value = list.items
    count.value = list.count
    loaded.value = true
    error.value = null
  } catch (e) {
    if (current.signal.aborted) return
    error.value = e instanceof Error ? e.message : String(e)
  }
  // Keep refreshing only while a protocol on this page is still being processed.
  if (protocols.value.some((p) => p.status === 'uploaded' || p.status === 'extracting')) {
    timer = window.setTimeout(() => load(), POLL_MS)
  }
}

defineExpose({ showNewest: () => load(0) })

onMounted(() => load())
onUnmounted(() => {
  controller?.abort()
  window.clearTimeout(timer)
})
</script>

<template>
  <section class="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
    <h2 class="mb-4 text-lg font-semibold text-slate-900">Protocols</h2>

    <p v-if="error" role="alert" class="mb-3 rounded-md bg-red-50 p-3 text-sm text-red-700">
      Can't load protocols: {{ error }}
      <button type="button" class="ml-2 underline" @click="load()">Try again</button>
    </p>
    <p v-if="!loaded && !error" class="text-sm text-slate-500">Loading…</p>
    <p v-else-if="loaded && count === 0" class="text-sm text-slate-500">
      No protocols yet. Upload the first one.
    </p>

    <ul class="divide-y divide-slate-100" aria-live="polite">
      <li v-for="protocol in protocols" :key="protocol.id" class="py-3">
        <div class="flex items-start justify-between gap-3">
          <div class="min-w-0">
            <button
              v-if="protocol.status === 'extracted'"
              type="button"
              class="text-left font-medium wrap-anywhere text-slate-900 underline decoration-slate-300 hover:decoration-slate-900"
              :aria-pressed="protocol.id === selectedId"
              @click="emit('select', protocol.id)"
            >
              {{ protocol.title }}
            </button>
            <span v-else class="font-medium wrap-anywhere text-slate-900">
              {{ protocol.title }}
            </span>
            <a
              :href="protocol.source_url"
              target="_blank"
              rel="noopener noreferrer"
              class="block truncate text-sm text-slate-500 hover:underline"
            >
              {{ protocol.source_url }}
            </a>
          </div>
          <span
            class="shrink-0 rounded-full px-2.5 py-0.5 text-xs font-medium"
            :class="STATUS[protocol.status].badge"
          >
            {{ STATUS[protocol.status].label }}
          </span>
        </div>
        <p v-if="protocol.error" class="mt-1 text-sm text-red-700">{{ protocol.error }}</p>
      </li>
    </ul>

    <nav
      v-if="count > PAGE_SIZE"
      class="mt-4 flex items-center justify-between text-sm text-slate-600"
      aria-label="Protocol list pages"
    >
      <button
        type="button"
        class="rounded-md border border-slate-300 px-3 py-1 disabled:opacity-50"
        :disabled="offset === 0"
        @click="load(Math.max(0, offset - PAGE_SIZE))"
      >
        Newer
      </button>
      <span>{{ offset + 1 }}–{{ lastShown }} of {{ count }}</span>
      <button
        type="button"
        class="rounded-md border border-slate-300 px-3 py-1 disabled:opacity-50"
        :disabled="lastShown >= count"
        @click="load(offset + PAGE_SIZE)"
      >
        Older
      </button>
    </nav>
  </section>
</template>
