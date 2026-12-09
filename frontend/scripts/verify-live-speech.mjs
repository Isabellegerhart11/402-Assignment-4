import assert from 'node:assert/strict'

import { LiveVoiceConversation } from '../src/voiceConversation.js'

class FakeEvents {
  constructor(label = '') {
    this.label = label
    this.readyState = 'open'
    this.listeners = new Map()
    this.sent = []
  }

  addEventListener(name, listener) {
    const listeners = this.listeners.get(name) ?? []
    listeners.push(listener)
    this.listeners.set(name, listeners)
  }

  removeEventListener(name, listener) {
    this.listeners.set(
      name,
      (this.listeners.get(name) ?? []).filter((item) => item !== listener),
    )
  }

  emit(name, payload = {}) {
    for (const listener of this.listeners.get(name) ?? []) listener(payload)
  }

  send(payload) {
    this.sent.push(payload)
  }

  close() {
    if (this.readyState === 'closed') return
    this.readyState = 'closed'
    this.emit('close')
  }
}

class FakePeer extends FakeEvents {
  constructor() {
    super()
    this.connectionState = 'new'
    this.iceGatheringState = 'complete'
    this.localDescription = null
    this.remoteDescription = null
    this.tracks = []
    this.channel = null
    this.closed = false
  }

  addTrack(track, stream) {
    this.tracks.push({ track, stream })
  }

  createDataChannel(label) {
    this.channel = new FakeEvents(label)
    return this.channel
  }

  async createOffer() {
    return { type: 'offer', sdp: 'v=0\r\na=offer' }
  }

  async setLocalDescription(description) {
    this.localDescription = description
  }

  async setRemoteDescription(description) {
    this.remoteDescription = description
  }

  close() {
    this.closed = true
  }
}

function peerFactory(peers) {
  return class extends FakePeer {
    constructor() {
      super()
      peers.push(this)
    }
  }
}

function microphone() {
  const track = { stopped: false, stop() { this.stopped = true } }
  return {
    track,
    getAudioTracks: () => [track],
    getTracks: () => [track],
  }
}

async function verifySuccessfulConversation() {
  const peers = []
  const mic = microphone()
  const microphoneStates = []
  const statuses = []
  const transcripts = []
  const sessions = []
  const audio = {
    srcObject: null,
    played: false,
    async play() { this.played = true },
  }
  let requestBody
  const conversation = new LiveVoiceConversation({
    decisionId: 'decision-123',
    audioElement: audio,
    mediaDevices: { getUserMedia: async (constraints) => {
      assert.deepEqual(constraints, { audio: true })
      return mic
    } },
    PeerConnection: peerFactory(peers),
    createMediaStream: (tracks) => ({ tracks }),
    fetchImpl: async (url, options) => {
      assert.equal(url, '/api/voice/sessions')
      requestBody = JSON.parse(options.body)
      return {
        ok: true,
        status: 201,
        json: async () => ({
          session: { id: 'live-test' },
          transport: { type: 'webrtc', sdp: 'v=0\r\na=answer' },
        }),
      }
    },
    onStatus: (status) => statuses.push(status),
    onMicrophone: (active) => microphoneStates.push(active),
    onTranscript: (entry) => transcripts.push(entry),
    onSession: (id) => sessions.push(id),
  })

  await conversation.start()
  const peer = peers[0]
  assert.equal(peer.channel.label, 'oai-events')
  assert.equal(requestBody.decision_id, 'decision-123')
  assert.equal(requestBody.sdp, 'v=0\r\na=offer')
  assert.deepEqual(peer.remoteDescription, { type: 'answer', sdp: 'v=0\r\na=answer' })
  assert.deepEqual(microphoneStates, [true])

  peer.emit('track', { track: { kind: 'audio' } })
  await Promise.resolve()
  assert.equal(audio.played, true)
  assert.equal(audio.srcObject.tracks[0].kind, 'audio')

  peer.channel.emit('message', {
    data: JSON.stringify({ type: 'session.started', session: { id: 'live-test' } }),
  })
  peer.channel.emit('message', {
    data: JSON.stringify({
      type: 'response.event',
      event: { type: 'response.output_audio_transcript.delta', delta: 'The analyst proposed buy.' },
    }),
  })
  peer.channel.emit('message', {
    data: JSON.stringify({
      type: 'conversation.item.input_audio_transcription.completed',
      transcript: 'What happened to the paper account?',
    }),
  })
  assert.equal(sessions.at(-1), 'live-test')
  assert.equal(transcripts[0].role, 'assistant')
  assert.equal(transcripts[1].role, 'user')
  assert.ok(statuses.at(-1).includes('Microphone is active'))

  conversation.end()
  assert.deepEqual(JSON.parse(peer.channel.sent.at(-1)), { type: 'session.close' })
  assert.equal(mic.track.stopped, false)
  peer.channel.emit('message', { data: JSON.stringify({ type: 'session.closed' }) })
  assert.equal(mic.track.stopped, true)
  assert.equal(peer.closed, true)
  assert.equal(audio.srcObject, null)
  assert.equal(microphoneStates.at(-1), false)
  assert.ok(statuses.at(-1).includes('released'))
}

async function verifyDeniedMicrophone() {
  const peers = []
  const microphoneStates = []
  let fetchCalled = false
  const conversation = new LiveVoiceConversation({
    decisionId: 'decision-denied',
    audioElement: { srcObject: null },
    mediaDevices: { getUserMedia: async () => { throw new Error('Permission denied') } },
    PeerConnection: peerFactory(peers),
    createMediaStream: (tracks) => ({ tracks }),
    fetchImpl: async () => { fetchCalled = true },
    onMicrophone: (active) => microphoneStates.push(active),
  })
  await assert.rejects(conversation.start(), /Permission denied/)
  assert.equal(fetchCalled, false)
  assert.equal(peers[0].closed, true)
  assert.equal(microphoneStates.at(-1), false)
}

async function verifyFailedExchangeCleanup() {
  const peers = []
  const mic = microphone()
  const microphoneStates = []
  const statuses = []
  const audio = { srcObject: { stale: true } }
  const conversation = new LiveVoiceConversation({
    decisionId: 'decision-failed',
    audioElement: audio,
    mediaDevices: { getUserMedia: async () => mic },
    PeerConnection: peerFactory(peers),
    createMediaStream: (tracks) => ({ tracks }),
    fetchImpl: async () => ({
      ok: false,
      status: 502,
      json: async () => ({ detail: 'GPT-Live unavailable' }),
    }),
    onMicrophone: (active) => microphoneStates.push(active),
    onStatus: (status) => statuses.push(status),
  })
  await assert.rejects(conversation.start(), /GPT-Live unavailable/)
  assert.equal(mic.track.stopped, true)
  assert.equal(peers[0].closed, true)
  assert.equal(audio.srcObject, null)
  assert.deepEqual(microphoneStates, [true, false])
  assert.ok(statuses.at(-1).includes('startup failed'))
}

await verifySuccessfulConversation()
await verifyDeniedMicrophone()
await verifyFailedExchangeCleanup()

console.log(JSON.stringify({
  status: 'passed',
  successful_webrtc_exchange: 'mocked',
  denied_microphone_cleanup: 'mocked',
  failed_connection_cleanup: 'mocked',
  end_releases_microphone: 'mocked',
}))
