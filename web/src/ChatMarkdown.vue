<script lang="ts">
import MarkdownIt from 'markdown-it'
// Model-authored HTML, links and remote images must never navigate the desktop bridge.
const markdown = new MarkdownIt({ html: false, breaks: true }).disable(['link', 'image', 'autolink'])
</script>
<script setup lang="ts">
import { computed } from 'vue'
const props = defineProps<{ text: string }>()
const html = computed(() => markdown.render(props.text))
</script>
<template><div class="reply-text markdown" v-html="html"></div></template>
