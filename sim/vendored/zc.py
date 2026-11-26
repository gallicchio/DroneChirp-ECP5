# Copied unchanged (apart from this line) from DroneSDR/sequence_notebooks/zc.py on 2026-11-22,
# so that sim/ runs without the DroneSDR repository beside it.
'''
A collection of ZC functions
'''

import numpy as np
from numpy import fft
from numpy.fft import fftshift, fftfreq

def zc_signal(sample_rate, nSamples, u=17, q=0, f_start=200e6, f_stop=800e6):
    '''
    returns a real signal, where a ZC sequence is created and "upconverted" to
    have a frequency spectrum between f_start and f_stop.
    
    This is all done in the FFT domain, by copying and pasting the 
    FFT of the ZC sequence into the appropriate bins of the target signal,
    which is nSamples at sample_rate.
    
    Often there isn't a spectral bin that exactly corresponds to f_start and f_stop,
    so we find the cloest ones.
    
    This all means that the actual integer length of the ZC sequence (NZC) depends 
    on all of these parameters, including the rounding to the nearest spectral bin.
    
    You do NOT want a window here for the repeated, circular correlation case.
    '''
    txfft_shifted_freq = fftshift(fftfreq(nSamples, 1/sample_rate))
    
    # Find the bins most closely corresponding to f_start and f_stop (inclusive)
    start_bin = np.argmin(np.abs(txfft_shifted_freq - f_start))
    stop_bin = np.argmin(np.abs(txfft_shifted_freq - f_stop))
    start_delta = txfft_shifted_freq[start_bin]-f_start
    stop_delta = txfft_shifted_freq[stop_bin]-f_stop
    print('f_start:', f_start, ' actual:', txfft_shifted_freq[start_bin], ' delta:', start_delta, 'or', start_delta/f_start*100, '%')
    print('f_stop:', f_stop, ' actual:', txfft_shifted_freq[stop_bin], ' delta:', stop_delta, 'or', stop_delta/f_stop*100, '%')
    
    neg_start_bin = np.where(txfft_shifted_freq == -txfft_shifted_freq[start_bin])[0][0]
    neg_stop_bin  = np.where(txfft_shifted_freq == -txfft_shifted_freq[stop_bin])[0][0]
    
    # The ZC sequence fills exactly these bins
    NZC = stop_bin - start_bin + 1
    print('NZC:', NZC, '  with small_factors:', small_factors(NZC)[1:])
    zu = zc_sequence(NZC, u, q)  # complex sequence
    
    # check that the spectrum is flat and with magnitude equak to NZC
    zufft = np.fft.fft(zu)
    assert( len(zufft) == NZC )
    # the way this FFT is normalized, it's mag^2 is NZC
    zzstar = zufft * zufft.conjugate()
    assert( np.allclose(zzstar, NZC) )
    
    # Check that the auto correlation is a Kronecker delta.
    auto_corr = np.fft.ifft(zzstar)
    kronecker = np.zeros_like(auto_corr)
    kronecker[0] = 1.0
    assert( np.allclose(auto_corr, kronecker*NZC, rtol=1e-05, atol=1e-05) )  # allowed looser rounding for RFSoC ARM
    
    # We want a version of the ZC sequence's FFT with the zero bin in the center
    zufft_shifted = fftshift(zufft)
    
    # start new longer complex fft array for one sequence worth of TX samples as containing all zeros.
    txfft_shifted = np.zeros(nSamples, dtype=zufft.dtype)
    # now "paste" in the sequence FFT at the appropriate spot in the longer tx FFT.
    txfft_shifted[start_bin:stop_bin+1] = zufft_shifted
    # now "paste" in the sequence FFT's reverse conjugate at the appropriate spot in the longer tx FFT.
    txfft_shifted[neg_stop_bin:neg_start_bin+1] += zufft_shifted[::-1].conjugate()

    txfft = fftshift(txfft_shifted)
    # optionally zero out DC bin here. Everything is AC coupled anyway and there's no use wasting power on it.
    txfft[0] = 0.0

    # Inverse FFT and check that the result is real
    tx_complex = np.fft.ifft(txfft)
    assert(np.allclose(tx_complex.imag, 0))  # Check that the IFFT is real
    tx = tx_complex.real # the real transmitted signal
    # TODO: maybe repeat this Nseq times before loading into TX DAC buffer. Use np.tile()
    return tx

def small_factors(n):
    mods = np.array(list(n % i for i in range(1, int(np.sqrt(n)) + 1)))
    return np.where(mods==0)[0]+1

def zc_sequence(NZC, u=17, q=0):
    '''
    returns a complex Zadoff-Chu sequence
    according to https://en.wikipedia.org/wiki/Zadoff%E2%80%93Chu_sequence
    This is the "ideal ZC sequence" or "Wikipedia ZC sequence" or "textbook ZC sequence"

    u is the interesting prime parameter
    q is a kind of shift. 
    q=0 is just a Chu sequence. Non-zero q is just cyclically-shifted and constant-phased
    '''
    # Boring parameters
    cf = NZC%2
    #assert(gcd(NZC,u)==1)  # If this fails, the spectrum won't be flat! It'll have periodic structure
    n = np.arange(NZC)  # index of sequence element. Others would call this i
    zu = np.exp(-1j*np.pi*u*n*(n+cf+2*q)/NZC)
    # Check that it's periodic even if NZC is even (even though Wikipedia clames otherwise)
    zu_next_element_off_the_end = np.exp(-1j*np.pi*u*NZC*(NZC+cf+2*q)/NZC)
    assert( np.isclose(zu[0], zu_next_element_off_the_end) )
    return zu

if __name__ == '__main__':
    samples = zc_signal(sample_rate=4e9, nSamples=2**15, u=1, q=0, f_start=600e6, f_stop=1200e6)
    for s in samples:
        print(s)