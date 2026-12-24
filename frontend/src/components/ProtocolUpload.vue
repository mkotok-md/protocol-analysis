<script setup lang="ts">
import { ref, useTemplateRef } from 'vue'
import { uploadProtocol, type Protocol } from '../api/protocols'

const emit = defineEmits<{ uploaded: [protocol: Protocol] }>()

const form = useTemplateRef<HTMLFormElement>('form')
const file = ref<File | null>(null)
const sourceUrl = ref('')
const title = ref('')
const uploading = ref(false)
const error = ref<string | null>(null)

function onFileChange(event: Event): void {
  file.value = (event.target as HTMLInputElement).files?.[0] ?? null
  error.value = null
}

async function submit(): Promise<void> {
  if (!file.value || uploading.value) return
  uploading.value = true
  error.value = null
  try {
    const protocol = await uploadProtocol({
      file: file.value,
      sourceUrl: sourceUrl.value,
      title: title.value,
    })
    form.value?.reset() // a file input can't be cleared through v-model
    file.value = null
    sourceUrl.value = ''
    title.value = ''
    emit('uploaded', protocol)
  } catch (e) {
    error.value = e instanceof Error ? e.message : String(e)
  } finally {
    uploading.value = false
  }
}
</script>

<template>
  <section class="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
    <h2 class="mb-4 text-lg font-semibold text-slate-900">Upload a protocol</h2>
    <form ref="form" class="space-y-4" @submit.prevent="submit">
      <label class="block text-sm font-medium text-slate-700">
        PDF file
        <input
          type="file"
          accept="application/pdf,.pdf"
          required
          class="mt-1 block w-full text-sm text-slate-600 file:mr-3 file:rounded-md file:border-0 file:bg-slate-100 file:px-3 file:py-2 file:text-sm file:text-slate-700"
          @change="onFileChange"
        />
      </label>
      <label class="block text-sm font-medium text-slate-700">
        Source URL
        <input
          v-model.trim="sourceUrl"
          type="url"
          required
          placeholder="https://www.protocols.io/view/…"
          class="mt-1 block w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900"
        />
      </label>
      <label class="block text-sm font-medium text-slate-700">
        Title (optional)
        <input
          v-model.trim="title"
          type="text"
          maxlength="255"
          placeholder="Defaults to the file name"
          class="mt-1 block w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900"
        />
      </label>
      <p class="text-xs text-slate-500">Public protocols only. Never upload client data.</p>
      <p v-if="error" role="alert" class="rounded-md bg-red-50 p-3 text-sm text-red-700">
        {{ error }}
      </p>
      <button
        type="submit"
        class="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700 disabled:opacity-50"
        :disabled="uploading"
      >
        {{ uploading ? 'Uploading…' : 'Upload' }}
      </button>
    </form>
  </section>
</template>
