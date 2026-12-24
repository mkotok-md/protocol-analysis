<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'
import { fetchHealth, type ComponentStatus, type Health } from '../api/health'

const health = ref<Health | null>(null)
const error = ref<string | null>(null)
const loading = ref(false)
let controller: AbortController | null = null

async function load(): Promise<void> {
  controller?.abort()
  controller = new AbortController()
  loading.value = true
  error.value = null
  try {
    health.value = await fetchHealth(controller.signal)
  } catch (e) {
    if (e instanceof DOMException && e.name === 'AbortError') return
    health.value = null
    error.value = e instanceof Error ? e.message : String(e)
  } finally {
    loading.value = false
  }
}

const components = (h: Health): [string, ComponentStatus][] => [
  ['Database', h.database],
  ['Redis', h.redis],
]

onMounted(load)
onUnmounted(() => controller?.abort())
</script>

<template>
  <section class="w-full max-w-md rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
    <header class="mb-4 flex items-center justify-between">
      <h2 class="text-lg font-semibold text-slate-900">Backend status</h2>
      <button
        type="button"
        class="rounded-md border border-slate-300 px-3 py-1 text-sm text-slate-700 hover:bg-slate-50 disabled:opacity-50"
        :disabled="loading"
        @click="load"
      >
        {{ loading ? 'Checking…' : 'Refresh' }}
      </button>
    </header>

    <p v-if="error" role="alert" class="rounded-md bg-red-50 p-3 text-sm text-red-700">
      Can't reach the backend: {{ error }}
    </p>

    <dl v-else-if="health" class="space-y-2" aria-live="polite">
      <div
        v-for="[name, component] in components(health)"
        :key="name"
        class="flex items-center justify-between rounded-md bg-slate-50 px-3 py-2"
      >
        <dt class="font-medium text-slate-800">{{ name }}</dt>
        <dd class="flex items-center gap-2 text-sm">
          <span
            class="inline-block h-2.5 w-2.5 rounded-full"
            :class="component.ok ? 'bg-emerald-500' : 'bg-red-500'"
            aria-hidden="true"
          />
          <span :class="component.ok ? 'text-emerald-700' : 'text-red-700'">
            {{ component.ok ? 'Up' : 'Down' }}
          </span>
          <span class="text-slate-500">({{ component.detail }})</span>
        </dd>
      </div>
    </dl>

    <p v-else class="text-sm text-slate-500">Checking…</p>
  </section>
</template>
