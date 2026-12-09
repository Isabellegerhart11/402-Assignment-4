function noop() {}

function errorText(error) {
  return error instanceof Error ? error.message : String(error)
}

function nestedTranscript(event) {
  if (!event || typeof event !== 'object') return null
  if (event.type === 'response.event' && event.event) {
    return nestedTranscript(event.event)
  }
  const type = String(event.type ?? '')
  if (!type.toLowerCase().includes('transcript')) return null
  const text = [event.delta, event.transcript, event.text].find(
    (value) => typeof value === 'string' && value.length,
  )
  if (!text) return null
  const lower = type.toLowerCase()
  return {
    role: lower.includes('input') || lower.includes('user') ? 'user' : 'assistant',
    text,
    final: lower.includes('done') || lower.includes('completed'),
    eventType: type,
  }
}

export class LiveVoiceConversation {
  constructor({
    decisionId,
    audioElement,
    fetchImpl = (...args) => fetch(...args),
    mediaDevices = navigator.mediaDevices,
    PeerConnection = RTCPeerConnection,
    createMediaStream = (tracks) => new MediaStream(tracks),
    onStatus = noop,
    onMicrophone = noop,
    onTranscript = noop,
    onSession = noop,
  }) {
    this.decisionId = decisionId
    this.audioElement = audioElement
    this.fetchImpl = fetchImpl
    this.mediaDevices = mediaDevices
    this.PeerConnection = PeerConnection
    this.createMediaStream = createMediaStream
    this.onStatus = onStatus
    this.onMicrophone = onMicrophone
    this.onTranscript = onTranscript
    this.onSession = onSession
    this.peer = null
    this.events = null
    this.microphone = null
    this.closeTimeout = null
    this.ready = false
    this.finalized = false
    this.cleaningUp = false
  }

  async start() {
    this.onStatus('Connecting to GPT-Live…')
    try {
      const connection = new this.PeerConnection()
      this.peer = connection
      connection.addEventListener('track', (event) => {
        if (!this.audioElement) return
        this.audioElement.srcObject = this.createMediaStream([event.track])
        this.audioElement.play?.().catch(() => {
          this.onStatus('Connected. Select play on the audio control to hear the answer.')
        })
      })
      connection.addEventListener('connectionstatechange', () => {
        if (['failed', 'disconnected'].includes(connection.connectionState)) {
          this.cleanup('Voice connection ended unexpectedly.')
        }
      })

      this.microphone = await this.mediaDevices.getUserMedia({ audio: true })
      this.onMicrophone(true)
      for (const track of this.microphone.getAudioTracks()) {
        connection.addTrack(track, this.microphone)
      }

      this.events = connection.createDataChannel('oai-events')
      this.events.addEventListener('message', ({ data }) => {
        let event
        try {
          event = JSON.parse(data)
        } catch {
          return
        }
        if (event.type === 'session.started') {
          this.ready = true
          this.onSession(event.session?.id ?? null)
          this.onStatus('Connected. Microphone is active; ask about the selected decision.')
          return
        }
        if (event.type === 'session.closed') {
          this.finalized = true
          this.cleanup('Voice conversation ended. Microphone released.')
          return
        }
        const transcript = nestedTranscript(event)
        if (transcript) this.onTranscript(transcript)
      })
      this.events.addEventListener('close', () => {
        if (!this.finalized) {
          this.cleanup('Voice connection closed. Microphone released.')
        }
      })

      const offer = await connection.createOffer()
      await connection.setLocalDescription(offer)
      await this.waitForIce(connection)
      const sdp = connection.localDescription?.sdp
      if (!sdp) throw new Error('The browser did not create a voice connection offer.')

      const response = await this.fetchImpl('/api/voice/sessions', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ decision_id: this.decisionId, sdp }),
      })
      const body = await response.json()
      if (!response.ok) throw new Error(body.detail ?? `Voice session HTTP ${response.status}`)
      if (!body.transport?.sdp) throw new Error('Voice session returned no connection answer.')
      this.onSession(body.session?.id ?? null)
      await connection.setRemoteDescription({ type: 'answer', sdp: body.transport.sdp })
      return body
    } catch (error) {
      this.cleanup(`Voice startup failed: ${errorText(error)}`)
      throw error
    }
  }

  waitForIce(connection) {
    if (connection.iceGatheringState === 'complete') return Promise.resolve()
    return new Promise((resolve, reject) => {
      const timeout = setTimeout(() => {
        connection.removeEventListener('icegatheringstatechange', onState)
        reject(new Error('Timed out while preparing the voice connection.'))
      }, 10000)
      const onState = () => {
        if (connection.iceGatheringState !== 'complete') return
        clearTimeout(timeout)
        connection.removeEventListener('icegatheringstatechange', onState)
        resolve()
      }
      connection.addEventListener('icegatheringstatechange', onState)
      onState()
    })
  }

  end() {
    if (this.ready && this.events?.readyState === 'open') {
      this.onStatus('Ending the voice conversation…')
      this.events.send(JSON.stringify({ type: 'session.close' }))
      this.closeTimeout = setTimeout(() => {
        this.cleanup('Voice close timed out. Microphone released.')
      }, 15000)
      return
    }
    this.cleanup('Voice conversation ended. Microphone released.')
  }

  cleanup(status = null) {
    if (this.cleaningUp) return
    this.cleaningUp = true
    this.finalized = true
    clearTimeout(this.closeTimeout)
    this.closeTimeout = null
    const microphone = this.microphone
    this.microphone = null
    microphone?.getTracks().forEach((track) => track.stop())
    const events = this.events
    this.events = null
    if (events?.readyState !== 'closed') events?.close()
    this.peer?.close()
    this.peer = null
    if (this.audioElement) this.audioElement.srcObject = null
    this.ready = false
    this.onMicrophone(false)
    if (status) this.onStatus(status)
  }
}
