// Downmix the browser's 16 kHz signal. No audio is played to the speakers.
class MonoCapture extends AudioWorkletProcessor {
  constructor(){
    super();
    this.data = new Float32Array(1024);
    this.n = 0;
    this.ending = false;
    this.port.onmessage = () => {
      this.ending = true;
      if (this.n) this.port.postMessage(this.data.slice(0, this.n));
      this.port.postMessage(null);
    };
  }
  process(inputs){
    if (this.ending) return false;
    const input = inputs[0];
    if (!input?.length) return true;
    for(let t=0;t<input[0].length;t++){
      let v=0;
      for(const ch of input) v+=ch[t];
      this.data[this.n++] = v/input.length;
      if(this.n===1024){
        this.port.postMessage(this.data,[this.data.buffer]);
        this.data=new Float32Array(1024); this.n=0;
      }
    }
    return true;
  }
}
registerProcessor('asterhall-capture', MonoCapture);
